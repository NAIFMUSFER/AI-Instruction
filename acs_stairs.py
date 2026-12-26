"""Explicit conceptual U stairs. Pure canonical authoring and geometry, never a renderer repair.

Only fresh-generation callers may author defaults. Imported/approved models are
read without modification. Components do not certify support, guards, headroom,
accessibility, fire escape, or a traversable navigation path.
"""
import copy
import hashlib
import json
import math
import re

from acs_geometry_contract import stair_room

EPS = 1e-6
SCHEMA = 'acs.stairs/1'
# A bounded default-authoring profile, deliberately below canonical admission's
# 900 kB/50k nodes. These do not redefine the limits for imported/authored models.
MAX_DEFAULT_CONNECTIONS = 128
MAX_DEFAULT_ROOM_INSTANCES = 512
MAX_DEFAULT_BYTES = 600_000
MAX_DEFAULT_NODES = 30_000


def _shape_valid(model):
    if not isinstance(model,dict) or not isinstance(model.get('floors'),dict) or not isinstance(model.get('levels'),list):
        return False
    if 'meta' in model and not isinstance(model['meta'],dict):
        return False
    for floor in model['floors'].values():
        if not isinstance(floor,dict) or not isinstance(floor.get('rooms'),list):
            return False
        for room in floor['rooms']:
            if not isinstance(room,dict) or ('objects' in room and (not isinstance(room['objects'],list) or any(not isinstance(o,dict) for o in room['objects']))):
                return False
    return all(isinstance(level,dict) for level in model['levels'])


def _stair_object(obj):
    return isinstance(obj,dict) and any(word in str(obj.get('kind') or obj.get('name') or '').lower()
                                        for word in ('stair','درج','سلم'))


def _validate_forms(model):
    for floor in model['floors'].values():
        for room in floor['rooms']:
            for obj in room.get('objects',[]):
                if _stair_object(obj) and 'form' in obj and obj['form']!='u_return':
                    raise ValueError('STAIR_FORM_UNSUPPORTED')


def _number(v):
    try:
        return type(v) in (int, float) and math.isfinite(v)
    except (OverflowError, ValueError):
        return False


def _q(v):
    return round(v, 6)


def _id(value):
    text = str(value)
    return text if len(text) <= 160 else text[:139] + '_' + hashlib.sha256(text.encode()).hexdigest()[:20]


def _elevation(level, model):
    if type(level.get('index')) is not int:
        raise ValueError('STAIR_LEVEL_INVALID')
    try:
        v = level.get('elevation') if 'elevation' in level else (
            level['index'] * model['floor_height'] if _number(model.get('floor_height')) else None)
    except OverflowError:
        raise ValueError('STAIR_ELEVATION_INVALID') from None
    if not _number(v):
        raise ValueError('STAIR_ELEVATION_NOT_SPECIFIED')
    return v


def _levels(model):
    raw = model.get('levels')
    if not isinstance(raw, list) or len(raw) > 64:
        raise ValueError('STAIR_LEVEL_INVALID')
    levels = []
    seen = set()
    for l in raw:
        if (not isinstance(l, dict) or not isinstance(l.get('template'),str) or
            type(l.get('index')) is not int or abs(l['index'])>9007199254740991 or
            l.get('template') not in model.get('floors', {})):
            raise ValueError('STAIR_LEVEL_INVALID')
        if l.get('index') in seen:
            raise ValueError('STAIR_LEVEL_INVALID')
        seen.add(l.get('index'))
        if l.get('kind') != 'roof':
            levels.append((l, _elevation(l, model)))
    levels.sort(key=lambda v: (v[1], v[0]['index']))
    if any(abs(a[1]-b[1]) < EPS for a,b in zip(levels, levels[1:])):
        raise ValueError('STAIR_LEVEL_ELEVATION_AMBIGUOUS')
    return levels


def resolve_stair_geometry(obj):
    """Return local unrotated boxes and rectangles from fully stated geometry.

    N risers per flight have N-1 treads; the intermediate landing and destination
    slab supply the final rise of their respective flights. Positive rotation
    subsequently maps +X toward +Z, matching the canonical compiler convention.
    """
    if not isinstance(obj, dict) or obj.get('kind') != 'stairs' or obj.get('form') != 'u_return':
        raise ValueError('STAIR_FORM_UNSUPPORTED')
    if not isinstance(obj.get('id'),str) or not obj['id'].strip() or len(obj['id'])>160:
        raise ValueError('STAIR_ID_NOT_SPECIFIED')
    s = obj.get('stair')
    if not isinstance(s, dict) or s.get('schema') != 'acs.stair/1':
        raise ValueError('STAIR_GEOMETRY_NOT_SPECIFIED')
    fields = ('flight_width_m','gap_m','tread_m','entry_landing_m','mid_landing_m','landing_thickness_m')
    if any(not _number(s.get(k)) or s[k] <= 0 for k in fields):
        raise ValueError('STAIR_GEOMETRY_INVALID')
    if any(not _number(obj.get(k)) for k in ('x','y','z','w','d','h','rot')):
        raise ValueError('STAIR_GEOMETRY_NOT_SPECIFIED')
    if obj['rot'] % 90 != 0:
        raise ValueError('STAIR_ROTATION_UNSUPPORTED')
    n = s.get('risers_per_flight')
    if type(n) is not int or not 2 <= n <= 32:
        raise ValueError('STAIR_RISER_COUNT_INVALID')
    if obj.get('count') != 1 or type(obj.get('count')) is not int or obj.get('dir') != 'x' or obj.get('pitch') != 1:
        raise ValueError('STAIR_REPETITION_UNSUPPORTED')
    if any(type(s.get(k)) is not int for k in ('source_level_index','target_level_index')):
        raise ValueError('STAIR_CONNECTION_NOT_SPECIFIED')
    if any(not _number(s.get(k)) for k in ('source_elevation_m','target_elevation_m')):
        raise ValueError('STAIR_CONNECTION_NOT_SPECIFIED')
    h = s['target_elevation_m'] - s['source_elevation_m']
    fw,gap,tread,entry,mid,thick = (s[k] for k in fields)
    w, d = 2*fw+gap, entry+(n-1)*tread+mid
    if h <= 0 or obj['y'] != 0 or h/2 < thick or any(abs(a-b)>EPS for a,b in ((obj['h'],h),(obj['w'],w),(obj['d'],d))):
        raise ValueError('STAIR_DIMENSION_MISMATCH')
    rise = h/(2*n); start=-d/2+entry; run=(n-1)*tread
    components=[]
    for flight in (1,2):
        for i in range(1,n):
            top = i*rise if flight==1 else h/2+i*rise
            z = start+(i-.5)*tread if flight==1 else start+run-(i-.5)*tread
            components.append({'id': 'f%d_t%02d'%(flight,i), 'role':'tread',
                'center': [_q((-(fw+gap)/2) if flight==1 else (fw+gap)/2), _q(top-rise/2), _q(z)],
                'size': [_q(fw),_q(rise),_q(tread)]})
    components.append({'id':'mid_landing','role':'mid_landing',
        'center':[0,_q(h/2-thick/2),_q(d/2-mid/2)],'size':[_q(w),_q(thick),_q(mid)]})
    return {'components':components, 'opening':[_q(-w/2),_q(start),_q(w),_q(d-entry)],
            'arrival':[_q(-w/2),_q(-d/2),_q(w),_q(entry)]}


def _world_rect(rect, obj, room):
    x,z,w,d=rect; turns=int(obj['rot']/90)%4
    def turn(a,b):
        return ((a,b),(-b,a),(-a,-b),(b,-a))[turns]
    points=[turn(a,b) for a,b in ((x,z),(x+w,z),(x+w,z+d),(x,z+d))]
    xs=[p[0]+room['rect'][0]+obj['x'] for p in points]
    zs=[p[1]+room['rect'][1]+obj['z'] for p in points]
    return [_q(min(xs)),_q(min(zs)),_q(max(xs)-min(xs)),_q(max(zs)-min(zs))]


def stair_connections(model):
    """Validate all U connections against current physical instances; never repair. A fault carries the
    storey of its stair (``exc.level``), for who tells the customer of it (fault_words)."""
    at=[None]
    try:
        return _connections(model,at)
    except ValueError as exc:
        exc.level=at[0]
        raise


def _connections(model, at):
    if not _shape_valid(model):
        raise ValueError('STAIR_MODEL_INVALID')
    _validate_forms(model)
    if not has_u_stairs(model):
        return []
    template_scope_aliases(model)
    for level in model.get('levels',[]):
        if isinstance(level,dict) and level.get('kind')=='roof':
            floor=model.get('floors',{}).get(level.get('template'),{})
            if any(isinstance(o,dict) and o.get('form')=='u_return' for r in floor.get('rooms',[]) for o in (r.get('objects') or [])):
                raise ValueError('STAIR_ROOF_ACCESS_UNSUPPORTED')
    levels=_levels(model); by_index={l['index']:(l,e) for l,e in levels}; out=[]; joined=_joined(model)
    for position,(level,elev) in enumerate(levels):
        for room in model['floors'][level['template']].get('rooms',[]):
            for obj in room.get('objects',[]) or []:
                if not isinstance(obj,dict) or obj.get('form') != 'u_return':
                    continue
                at[0]=level
                geometry=resolve_stair_geometry(obj); s=obj['stair']
                target=by_index.get(s['target_level_index'])
                if (s['source_level_index']!=level['index'] or abs(s['source_elevation_m']-elev)>EPS or
                    target is None or abs(target[1]-s['target_elevation_m'])>EPS or
                    position+1>=len(levels) or levels[position+1][0]['index']!=target[0]['index']):
                    raise ValueError('STAIR_CONNECTION_STALE')
                upper=_stair_above(joined,level['template'],room,target[0]['template'])
                if upper is None:
                    raise ValueError('STAIR_CORE_ALIGNMENT_CHANGED')
                arrival=_arrives(obj,geometry,room,upper,model.get('wall_t'))
                out.append({'source_level_index':level['index'],'target_level_index':target[0]['index'],
                    'room_id':room.get('id'),'target_room_id':upper.get('id'),
                    'core_id':room.get('core_id'),'source_object_id':obj.get('id'), 'object':obj,
                    'opening':_world_rect(geometry['opening'],obj,room),
                    'arrival':arrival})
    return out


def _arrives(obj, geometry, room, upper, wall):
    """The strip a stair arrives on, when it stands inside its room and the doors of its two rooms open on the strip."""
    rc=room.get('rect')
    if not isinstance(rc,list) or len(rc)!=4 or any(not _number(v) for v in rc) or not _number(wall) or wall<=0:
        raise ValueError('STAIR_CORE_DIMENSION_NOT_SPECIFIED')
    box=_world_rect([-obj['w']/2,-obj['d']/2,obj['w'],obj['d']],obj,room)
    if box[0]<rc[0]+wall/2-EPS or box[1]<rc[1]+wall/2-EPS or box[0]+box[2]>rc[0]+rc[2]-wall/2+EPS or box[1]+box[3]>rc[1]+rc[3]-wall/2+EPS:
        raise ValueError('STAIR_CORE_TOO_SMALL')
    arrival=_world_rect(geometry['arrival'],obj,room)
    if not all(_entry_matches(r,arrival,obj['rot'],wall,_apart(room,r)) for r in (room,upper)):
        raise ValueError('STAIR_ENTRY_CHANGED')
    return arrival


def _joined(model):
    """{template: {core: stair room}}, joined between the storeys by acs_core_align: this stair joins what
    the review passed as one. It wanted one written id and two rooms equal to the last digit, so a stair
    approved with two hidden ids, or 5 cm off, was drawn on the sheets and refused here (26 Dec 2026)."""
    from acs_core_align import cores
    out={}
    for row in cores(model):
        if stair_room(row['room']):
            out.setdefault(row['template'],{})[row['core']]=row['room']
    return out


def _stair_above(joined, template, room, above):
    """The room of ``above`` where the stair of ``room`` arrives, or None: one core in one place."""
    from acs_core_align import same_place
    core=next((c for c,r in joined.get(template,{}).items() if r is room),None)
    upper=joined.get(above,{}).get(core)
    return upper if upper is not None and same_place(room['rect'],upper['rect']) else None


def _apart(room, other):
    """How far two rooms of one stair stand apart: its arrival strip may miss the other's wall by that."""
    return EPS+max(abs(a-b) for a,b in zip(room['rect'],other['rect']))


def _entry_matches(room, arrival, rotation, wall, slack):
    doors=room.get('doors') or []
    if len(doors)!=1 or not isinstance(doors[0],dict):
        return False
    door=doors[0]; edge=('N','E','S','W')[int(rotation/90)%4]
    if door.get('edge')!=edge or not _number(door.get('offset')) or not _number(door.get('width')) or door['width']<=0:
        return False
    x,z,w,d=room['rect']; ax,az,aw,ad=arrival
    fixed={'N':(az,z+wall/2),'S':(az+ad,z+d-wall/2),
           'E':(ax+aw,x+w-wall/2),'W':(ax,x+wall/2)}[edge]
    if abs(fixed[0]-fixed[1])>slack:
        return False
    center=(x if edge in ('N','S') else z)+door['offset']
    a0,a1=(ax,ax+aw) if edge in ('N','S') else (az,az+ad)
    return center-door['width']/2>=a0-slack and center+door['width']/2<=a1+slack


def _cores(model, level):
    rooms=model['floors'][level['template']].get('rooms',[])
    return [r for r in rooms if stair_room(r)]


def has_u_stairs(model):
    if not _shape_valid(model):
        return False
    return any(isinstance(o,dict) and o.get('form')=='u_return'
               for f in model.get('floors',{}).values() if isinstance(f,dict)
               for r in f.get('rooms',[]) if isinstance(r,dict)
               for o in (r.get('objects') or []))


def has_stair_forms(model):
    """Narrow new-feature admission; legacy diagnostic rendering stays unchanged."""
    floors=model.get('floors') if isinstance(model,dict) else None
    if not isinstance(floors,dict):
        return False
    for floor in floors.values():
        rooms=floor.get('rooms') if isinstance(floor,dict) else None
        for room in rooms if isinstance(rooms,list) else []:
            objects=room.get('objects') if isinstance(room,dict) else None
            for obj in objects if isinstance(objects,list) else []:
                if isinstance(obj,dict) and (obj.get('form')=='u_return' or (_stair_object(obj) and 'form' in obj)):
                    return True
    return False


def _uses_stair_contract(model):
    """Select stair-specific admission without replacing generic provenance.

    A malformed non-stair collection still belongs to the established handoff
    provenance boundary. Explicit stair declarations remain strict even inside
    an incorrectly shaped collection; this detector never legitimizes it.
    """
    if not isinstance(model,dict):return False
    meta=model.get('meta')
    if isinstance(meta,dict) and 'acs_stairs' in meta:return True
    levels=model.get('levels')
    if isinstance(levels,list) and any(isinstance(level,dict) and
        ('stair_source_template' in level or 'stair_template_instance' in level) for level in levels):
        return True
    floors=model.get('floors')
    if not isinstance(floors,dict):return False
    for floor in floors.values():
        rooms=floor.get('rooms') if isinstance(floor,dict) else None
        for room in rooms if isinstance(rooms,list) else []:
            objects=room.get('objects') if isinstance(room,dict) else None
            if isinstance(objects,list):candidates=objects
            elif isinstance(objects,dict):candidates=[objects,*objects.values()]
            else:continue
            for obj in candidates:
                if isinstance(obj,dict) and ('stair_provenance' in obj or obj.get('form')=='u_return' or
                    (_stair_object(obj) and 'form' in obj)):
                    return True
    return False


def template_scope_aliases(model):
    """Validate canonical instance scope, never accept a bare lineage label.

    This is a declared canonical scope relationship, not an attestation of who
    authored a model. Provider-generated system metadata is rejected separately
    at the fresh-generation boundary. Locks bind these records with the model.
    """
    result={}; levels=model.get('levels') or []; floors=model.get('floors') or {}
    for level in levels:
        if not isinstance(level,dict) or not ({'stair_source_template','stair_template_instance'} & set(level)):
            continue
        source=level.get('stair_source_template'); template=level.get('template'); record=level.get('stair_template_instance')
        if (not isinstance(source,str) or not source.strip() or len(source)>160 or source not in floors or
            not isinstance(template,str) or template not in floors or source==template or not isinstance(record,dict) or
            record.get('schema')!='acs.stair-template-instance/1' or record.get('source_template')!=source or
            record.get('template')!=template or type(record.get('level_index')) is not int or record.get('level_index')!=level.get('index') or
            sum(l.get('template')==template for l in levels if isinstance(l,dict))!=1 or
            not any(l.get('template')==source and 'stair_source_template' not in l for l in levels if isinstance(l,dict))):
            raise ValueError('STAIR_TEMPLATE_SCOPE_INVALID')
        def mapping(key):
            return [{'id':r.get('id'),'role':r.get('role')} for r in floors[key].get('rooms',[])]
        original=mapping(source); variant=mapping(template)
        if (not original or any(not isinstance(r['id'],str) or not r['id'].strip() or len(r['id'])>160 for r in original) or
            len({r['id'] for r in original})!=len(original) or original!=variant or original!=record.get('room_mapping')):
            raise ValueError('STAIR_TEMPLATE_SCOPE_CHANGED')
        result.setdefault(template,set()).add(source)
    return result


def validate_stair_report(model):
    meta=model.get('meta')
    if not isinstance(meta,dict) or 'acs_stairs' not in meta:
        return
    report=meta['acs_stairs']; connections=stair_connections(model)
    if any(not isinstance(c['object'].get('stair_provenance',{}),dict) for c in connections):
        raise ValueError('STAIR_PROVENANCE_INVALID')
    generated=sum(c['object'].get('stair_provenance',{}).get('source')=='system_default' for c in connections)
    if (not isinstance(report,dict) or report.get('schema')!=SCHEMA or report.get('source')!='system_default' or
        report.get('physical_traversal')!='NOT_VERIFIED' or type(report.get('generated_connections')) is not int or
        report['generated_connections']!=generated or not isinstance(report.get('unsupported'),list)):
        raise ValueError('STAIR_REPORT_INVALID')


def _resource_limited(model, levels):
    """Conservative prospective output admission before core searches or cloning."""
    physical_rooms=sum(len(model['floors'][l['template']]['rooms']) for l,_ in levels)
    cores=sum(stair_room(r) for r in model['floors'][levels[0][0]['template']]['rooms'])
    prospective=cores*(len(levels)-1)
    if prospective==0:
        return False
    if physical_rooms>MAX_DEFAULT_ROOM_INSTANCES or prospective>MAX_DEFAULT_CONNECTIONS:
        return True
    # Bound traversal and scalar encoding before serializing even the input.
    nodes=0;text_size=0;stack=[(model,0)]
    while stack:
        value,depth=stack.pop();nodes+=1
        if nodes>MAX_DEFAULT_NODES or depth>32:
            return True
        if isinstance(value,(dict,list)):
            if nodes+len(stack)+len(value)>MAX_DEFAULT_NODES:
                return True
            if isinstance(value,dict):
                for key in value:
                    if not isinstance(key,str):return True
                    text_size+=len(key)
                stack.extend((v,depth+1) for v in value.values())
            else:stack.extend((v,depth+1) for v in value)
        elif isinstance(value,str):text_size+=len(value)
        elif type(value) in (int,float) and (not _number(value) or abs(value)>9007199254740991):return True
        elif value is not None and type(value) not in (int,float,bool):return True
        if text_size>MAX_DEFAULT_BYTES:return True
    # Native Python and JS serializers disagree about e.g.1.0 versus1. Charge
    # each finite safe-range number32bytes instead: a shared conservative upper
    # bound, with exact UTF8 JSON string and punctuation costs. This is admission
    # accounting only; no canonical number is converted or rounded.
    weights={}
    def weight(value):
        if isinstance(value,dict):
            size=2+max(0,len(value)-1);count=1
            for key,child in value.items():
                b,n=weight(child);size+=len(json.dumps(key,ensure_ascii=False).encode('utf-8'))+1+b;count+=n
            weights[id(value)]=(size,count)
            return size,count
        if isinstance(value,list):
            children=[weight(child) for child in value]
            result=(2+max(0,len(value)-1)+sum(b for b,_ in children),1+sum(n for _,n in children))
            weights[id(value)]=result
            return result
        if value is None:return 4,1
        if type(value) is bool:return (4 if value else 5),1
        if type(value) in (int,float):return 32,1
        return len(json.dumps(value,ensure_ascii=False).encode('utf-8')),1
    try:
        size,nodes=weight(model)
    except (ValueError,OverflowError,UnicodeError,RecursionError):
        return True
    # Every repeated occupied template is conservatively treated as requiring
    # variants. A floor copy plus its identity map is bounded by two copies;
    # 2048 bytes/32 nodes allow the instance record and bounded template ID.
    counts={}
    for level,_ in levels:counts[level['template']]=counts.get(level['template'],0)+1
    preserve={l['template'] for l in model['levels'] if l.get('kind')=='roof'}
    for template,count in counts.items():
        extra=max(0,count-(0 if template in preserve else 1))
        if not extra:continue
        floor=model['floors'][template]
        floor_bytes,floor_nodes=weights[id(floor)]
        size+=extra*(2*floor_bytes+2048);nodes+=extra*(2*floor_nodes+32)
    # New objects have bounded IDs and fixed numeric fields. This deliberately
    # overestimates both objects and report rows, including optional provenance.
    size+=prospective*4096+2048;nodes+=prospective*96+64
    return size>MAX_DEFAULT_BYTES or nodes>MAX_DEFAULT_NODES


CODE_MIN_ENTRY_M = .85


def unit_ids(model):
    """The dwelling units (``unit_id``) on the storeys of a plan, its roof levels left out."""
    occupied={lv.get('template') for lv in model.get('levels') or [] if isinstance(lv,dict) and lv.get('kind')!='roof'}
    return {r['unit_id'] for template,floor in (model.get('floors') or {}).items()
            if template in occupied and isinstance(floor,dict)
            for r in floor.get('rooms') or [] if isinstance(r,dict) and isinstance(r.get('unit_id'),str) and r['unit_id']}


def serves_several_dwellings(model, room):
    """True when a stair room is the common stair of several dwellings, by the plan
    alone: the building is a dwelling, the room belongs to no unit, and the building
    holds more than one unit or its type names flats (acs_life_safety.stair_served
    adds what the review's brief says)."""
    import re
    import acs_drafting_standards as STD
    meta=model.get('meta') if isinstance(model.get('meta'),dict) else {}
    kind=meta.get('type','residential')
    if not STD.residential_type(kind) or (isinstance(room.get('unit_id'),str) and room['unit_id']):
        return False
    return len(unit_ids(model))>1 or bool(set(re.findall(r"[^\W\d_]+",str(kind).lower())) & STD.APARTMENT_TYPE_WORDS)


def _default_profiles(h, model, room):
    """(risers per flight, tread, flight width, entry landing, mid landing) of the
    default U stair, most comfortable first (review 2026-12-01 #6: it was 9 risers
    per flight, a 0.25 tread and 0.90 flights, below the IRC's 0.254 and 0.914):
    landings as deep as its flights. A stair several dwellings share first tries the
    planning width ACS's own review measures it against (MAIN_STAIR_WIDTH_MIN_M,
    1.2 m; architect's audit 2026-12-23: a 25 x 30 m apartment building got one
    dwelling's 1.0 m flights in a room that holds 1.2 m ones), on a dwelling's steps
    and then on a common stair's, whose run is shorter. Then the code-minimum stair
    for a core too small for it (the 4 x 4 m core of the residential layouts): never
    below the code limits of acs_drafting_standards.STAIR, its half landing as deep as
    a flight, its entry strip CODE_MIN_ENTRY_M (the floor beyond the core's door
    completes it, as the 0.9 m strip of the old default did)."""
    import acs_drafting_standards as STD
    if not _number(h) or h<=0:
        return []
    kind='dwelling' if STD.residential_type((model.get('meta') or {}).get('type','residential')) else 'general'
    code=STD.STAIR[kind]
    width=STD.STAIR_COMFORT[kind]['flight_width_m']['value']
    n=max(2,math.ceil(h/(2*code['riser_max_m']['value'])-1e-9))
    rows=[(kind,width)]
    if kind=='dwelling' and serves_several_dwellings(model,room):
        shared=STD.MAIN_STAIR_WIDTH_MIN_M['shared']['value']
        rows=[(kind,shared),('general',shared)]+rows
    profiles=[]
    for row,w in rows:
        risers,_,tread=STD.comfortable_stair(h,row,even=True)
        profiles.append((risers//2,tread,w,w,w))
    return profiles+[
            (n,code['tread_min_m']['value'],code['width_min_m']['value'],CODE_MIN_ENTRY_M,code['width_min_m']['value'])]


def _default_stair(model, core, level, elev, room, target, target_elev, target_room, profile):
    """One default U stair object for one core connection, or (None, code)."""
    rc=room.get('rect'); wall=model.get('wall_t')
    if not isinstance(rc,list) or len(rc)!=4 or any(not _number(v) for v in rc) or not _number(wall) or wall<=0:
        return None,'STAIR_CORE_DIMENSION_NOT_SPECIFIED'
    doors=room.get('doors') or []
    edges={d.get('edge') for d in doors if isinstance(d,dict)}
    if len(edges)!=1 or len(doors)!=1 or next(iter(edges),None) not in ('N','E','S','W'):
        return None,'STAIR_ENTRY_UNSUPPORTED'
    door=doors[0]; edge=door['edge']; rot={'N':0,'E':90,'S':180,'W':270}[edge]
    h=target_elev-elev
    if not 2.4-EPS<=h<=3.6+EPS:
        return None,'STAIR_DEFAULT_RISE_UNSUPPORTED'
    n,tread,flight,entry,mid,gap=(*profile,.1)[:6]          # a stair drawn again keeps its own gap (_own_profiles)
    w,d=_q(2*flight+gap),_q(entry+(n-1)*tread+mid); fw,fd=(w,d) if rot%180==0 else (d,w)
    if rc[2]<fw+wall-EPS or rc[3]<fd+wall-EPS:
        return None,'STAIR_CORE_TOO_SMALL'
    offset=door.get('offset'); width=door.get('width')
    if not _number(offset) or not _number(width) or width<=0 or width>w:
        return None,'STAIR_ENTRY_UNSUPPORTED'
    # Centre the entry strip on the actual door, placing its outer
    # edge at the internal wall face. No room dimension is changed.
    x=offset if edge in ('N','S') else (wall/2+d/2 if edge=='W' else rc[2]-wall/2-d/2)
    z=offset if edge in ('E','W') else (wall/2+d/2 if edge=='N' else rc[3]-wall/2-d/2)
    if x-fw/2<wall/2-EPS or x+fw/2>rc[2]-wall/2+EPS or z-fd/2<wall/2-EPS or z+fd/2>rc[3]-wall/2+EPS:
        return None,'STAIR_ENTRY_UNSUPPORTED'
    base=_id('stairs_'+core+'_'+str(level['index'])+'_'+str(target['index']))
    used_ids={item.get('id') for values in room.values() if isinstance(values,list)
              for item in values if isinstance(item,dict) and isinstance(item.get('id'),str)}
    object_id=base;k=2
    while object_id in used_ids:
        suffix='_'+str(k);object_id=base[:160-len(suffix)]+suffix;k+=1
    obj={'id':object_id,
         'kind':'stairs','form':'u_return','x':_q(x),'z':_q(z),'y':0,'w':w,'d':d,'h':_q(h),
         'rot':rot,'count':1,'pitch':1,'dir':'x',
         'stair':{'schema':'acs.stair/1','source_level_index':level['index'],'target_level_index':target['index'],
             'source_elevation_m':elev,'target_elevation_m':target_elev,'flight_width_m':flight,'gap_m':gap,
             'tread_m':tread,'risers_per_flight':n,'entry_landing_m':entry,'mid_landing_m':mid,
             'landing_thickness_m':.15},
         'stair_provenance':{'source':'system_default','source_room_id':room.get('id'),'core_id':core}}
    geometry=resolve_stair_geometry(obj)
    arrival=_world_rect(geometry['arrival'],obj,room)
    if not _entry_matches(target_room,arrival,rot,wall,_apart(room,target_room)):
        return None,'STAIR_ENTRY_UNSUPPORTED'
    return obj,None


def _any_stair(room):
    return any(isinstance(o,dict) and (o.get('form')=='u_return' or _stair_object(o)) for o in room.get('objects') or [])


def _runs(model, levels, joined):
    """The stair rooms that stand one over the other in storeys that follow each other: [[(level, height, room), ...]]."""
    runs=[]
    for at,(level,elev) in enumerate(levels):
        for room in _cores(model,level):
            run=next((r for r in runs if r[-1][0] is levels[at-1][0]
                      and _stair_above(joined,r[-1][0]['template'],r[-1][2],level['template']) is room),None)
            if run is None:
                runs.append([(level,elev,room)])
            else:
                run.append((level,elev,room))
    return runs


def _sizes(obj):
    """(tread, flight width, entry landing, mid landing, gap) of a stair ACS drew, or None where one is no size."""
    s=obj.get('stair') if isinstance(obj.get('stair'),dict) else {}
    out=tuple(s.get(k) for k in ('tread_m','flight_width_m','entry_landing_m','mid_landing_m','gap_m'))
    return out if all(_number(v) and v>0 for v in out) else None


def _own_profiles(obj, h, code):
    """The measures of ``obj``, a stair ACS drew, for a storey ``h`` high, as _default_profiles gives them: with steps no
    higher than its own, then no higher than the code's (``code``, the last of _default_profiles)."""
    sizes=_sizes(obj); n,was=obj['stair'].get('risers_per_flight') if sizes else None,obj.get('h')
    if type(n) is not int or n<2 or not _number(was) or was<=0:
        return []
    return [(m,*sizes) for m in dict.fromkeys((max(2,math.ceil(h*n/was-1e-9)),code[0])) if m<=32]


def _moved(obj, core, low, over, wall):
    """``obj``, a stair ACS drew, between its storey and the one over it now ((level, height, room) each), where it stands
    in its room as it did and they are as far apart; else None."""
    out=copy.deepcopy(obj)
    joins={'source_level_index':low[0]['index'],'target_level_index':over[0]['index'],'source_elevation_m':low[1],'target_elevation_m':over[1]}
    try:
        resolve_stair_geometry(out)
        if any(out['stair'][k]!=v for k,v in joins.items()):
            out['stair'].update(joins); out['id']=_id('stairs_%s_%d_%d'%(core,low[0]['index'],over[0]['index']))
        _arrives(out,resolve_stair_geometry(out),low[2],over[2],wall)
        return out
    except ValueError:
        return None


def _drawn_again(model, levels, joined, had, report, stops):
    """The cores that hold a stair ACS had drawn, for the storeys a written edit leaves: (their stairs, as ``plans`` of
    with_default_stairs; their rooms). ``had``: (what the reply gives of those stairs, what the plan had), each _drew.

    A stair joins its storey to the one over it now, by the measures the reply gives it, else by the ones it had; a
    storey put in its core takes those of the stair next to it. It was drawn at ACS's usual measures, and the 1.20 m the
    customer had asked for was lost with the next storey (26 Dec 2026). A stair ACS did not draw stays where it is, and
    ACS's own stay beside it. A core of ACS's alone that takes no stair somewhere is left whole to its rooms: the sheets
    draw no stair in a room one arrives in from below (acs_plan_drafting._more_stairs)."""
    plans=[]; spoken=[]
    for run in _runs(model,levels,joined):
        drew=[[d[key] for d in had if key in d] for level,_,room in run for key in [(level.get('id'),room.get('id'))]]
        if not any(drew):
            continue
        spoken+=[room for _,_,room in run]; first=run[0][2]
        core=next(c for c,r in joined[run[0][0]['template']].items() if r is first)
        free=[n for n in range(len(run)-1) if not _any_stair(run[n][2])]
        usual=[_default_profiles(over[1]-low[1],model,low[2]) for low,over in zip(run,run[1:])]

        def choices(n, whole):
            low,over=run[n],run[n+1]; at=(model,core,*low,*over)
            near=min((m for m in range(len(run)) if drew[m]),key=lambda m:(abs(m-n),m>n))
            for obj in () if whole else drew[near]:
                if near==n:
                    yield _moved(obj,core,low,over,model.get('wall_t')),None,True
                for profile in _own_profiles(obj,over[1]-low[1],usual[n][-1]):
                    yield *_default_stair(*at,profile),near==n
            for profile in usual[n]:
                yield *_default_stair(*at,profile),False

        def drawn(whole):
            """{place in the run: (stair, by its own measures) or the code of what stops it}, and whether a landing did."""
            out={}; short=False
            for n in free:
                out[n]=None
                for obj,code,own in choices(n,whole):
                    if obj is None:
                        out[n]=code or out[n]; continue
                    under=out.get(n-1)
                    # A flight starts on the landing the one under it ends on: over a shallower one it would start past its edge.
                    if not whole and isinstance(under,tuple) and not (own and under[1]) and (
                            obj['stair']['entry_landing_m']>under[0]['stair']['entry_landing_m']+EPS):
                        short=True; continue
                    out[n]=(obj,own); break
            return out,short

        # A storey more is not given flights under the code, which an older plan's may be: its core is then drawn whole.
        whole=any(not drew[n] for n in free) and any(
            v and (v[0]<usual[n][-1][1]-EPS or v[1]<usual[n][-1][2]-EPS) for n in free for v in map(_sizes,drew[n][:1]))
        found,short=drawn(whole)
        if short and not all(isinstance(v,tuple) for v in found.values()):
            found,_=drawn(True)
        stopped=[n for n in free if not isinstance(found[n],tuple)]
        if len(free)==len(run)-1 and stopped:
            found={n:found[n] for n in stopped}
        plans+=[(run[n][0]['index'],run[n][2].get('id'),{**drew[n][0],**v[0]} if drew[n] else v[0]) for n,v in found.items() if isinstance(v,tuple)]
        ends=[(found[n],run[n],run[n+1][0],(run[n][2],run[n+1][2])) for n in stopped]
        if run[-1][0] is not levels[-1][0]:
            over=next(b[0] for a,b in zip(levels,levels[1:]) if a[0] is run[-1][0])
            ends.append(('STAIR_CORE_ALIGNMENT_CHANGED',run[-1],over,(run[-1][2],)))
        for code,low,over,rooms in ends:
            report['unsupported'].append({'core_id':first.get('core_id'),'room_id':first.get('id'),'code':code})
            stops.append((report['unsupported'][-1],low[0],over,rooms))
    return plans,spoken


def _shown(model):
    """{(id of a storey, id of its stair room): the stair the sheets draw up from it in a room that holds none}."""
    from acs_plan_drafting import drawn_room_stairs
    try:
        return {(level.get('id'),room.get('id')):item for level,room,item,_ in drawn_room_stairs(model) if item and room
                and item.get('basis')=='STAIR_ROOM' and (item.get('connects') or {}).get('above') is not None and not _any_stair(room)}
    except Exception:
        return {}                                           # as _drawn_up


def _shown_profiles(item, was, code, under):
    """The measures of ``item``, a stair the sheets draw in its room (_shown), as _default_profiles gives them, where none
    is under the code's (``code``, the last of those). A room as large as it was keeps the width they drew there before
    the edit (``was``), unless the edit names one. A stair starts on the landing the one ``under`` it ends on: over a
    shallower one it is no deeper there, and no wider than that stair, whose landing is as deep as its flights."""
    frame=item['frame']; n,tread,mid=item['risers_per_flight'],item['tread_m'],frame['mid']
    flight=min(item['flight_width_m'],_q((frame['span']-.1)/2))
    if was and 'flight_width_m' not in item['stated'] and all(was['frame'][k]==frame[k] for k in ('length','span')):
        flight=min(flight,was['flight_width_m'])
    entry=_q(frame['length']-(n-1)*tread-mid)
    if under and under['stair']['entry_landing_m']<entry-EPS:
        entry=under['stair']['entry_landing_m']; flight=min(flight,under['stair']['flight_width_m'])
    if any(a<b-EPS for a,b in zip((n,tread,flight,entry,mid),code)):
        return []
    return [(n,tread,flight,entry,mid,gap) for gap in dict.fromkeys((frame['gap'],.1)) if gap>EPS]


def with_default_stairs(model, stops=None, had=(), shown=({},{})):
    """Author defaults only at a fresh-generation boundary, or for the storeys a written edit
    leaves (redraw_stairs); return (model, report, reason).

    Whole core chains are admitted together so unsupported intermediate geometry
    cannot leave a falsely continuous connection. Authored objects are retained.
    ``stops``, a list, receives (row of the report, level below, level above, their rooms) for each
    chain that ended between two storeys: the report itself says no storey (its twin stairs.mjs).
    ``had``: the stairs ACS had drawn before a written edit (_drew); their cores are _drawn_again.
    ``shown``: the stairs the sheets of the plan before the edit drew in their rooms, and those they draw now (_shown). A
    core he had seen a stair in keeps the one its room gives: drawn at ACS's usual measures, a stair of 1.35 m on every
    sheet came back at 1.00 m from the first edit of a storey (26 Dec 2026).
    """
    if not _shape_valid(model):
        return model,None,'STAIR_MODEL_INVALID'
    try:
        _validate_forms(model)
    except ValueError as exc:
        return model,None,str(exc)
    if isinstance(model.get('meta'),dict) and 'acs_stairs' in model['meta']:
        try:
            validate_stair_report(model)
            return model,model['meta']['acs_stairs'],None
        except ValueError as exc:
            return model,None,str(exc)
    try:
        levels=_levels(model)
    except ValueError as exc:
        return model,None,str(exc)
    report={'schema':SCHEMA,'source':'system_default','generated_connections':0,'unsupported':[],
            'physical_traversal':'NOT_VERIFIED',
            'not_verified':['structure','guards','headroom','accessibility','fire escape','code compliance']}
    if len(levels)<2:
        return model,report,'STAIR_NOT_APPLICABLE'
    if _resource_limited(model,levels):
        report['unsupported']=[{'code':'STAIR_RESOURCE_LIMIT'}]
        # No allocation of a new model and no claimed provenance is attached.
        # Fresh-generation callers must reject this result before publication.
        return model,report,'STAIR_RESOURCE_LIMIT'
    first_cores=_cores(model,levels[0][0]); joined=_joined(model)
    plans,again=_drawn_again(model,levels,joined,had,report,stops) if had else ([],[])
    for first in first_cores:
        if any(first is room for room in again):
            continue
        core=next((c for c,r in joined.get(levels[0][0]['template'],{}).items() if r is first),None)
        code='STAIR_CORE_ID_NOT_SPECIFIED' if core is not None and len(core)>160 else None; chain=[]; between=None
        for level,elev in levels:
            room=_stair_above(joined,chain[-1][0]['template'],chain[-1][2],level['template']) if chain else first
            if core is None or room is None:
                code=code or 'STAIR_CORE_ALIGNMENT_CHANGED'; between=(chain[-1][0],level,(chain[-1][2],)) if chain else None;break
            chain.append((level,elev,room))
            if any(isinstance(o,dict) and (o.get('form')=='u_return' or _stair_object(o))
                for o in (room.get('objects') or [])):
                code=code or 'STAIR_AUTHORED_GEOMETRY_PRESERVED'
        proposed=[]; seen=any((level.get('id'),room.get('id')) in shown[0] for level,_,room in chain)
        if not code:
            for (level,elev,room),(target,target_elev,target_room) in zip(chain,chain[1:]):
                obj=None
                # A stair several dwellings share at its planning width, then a comfortable
                # stair, when it fits its core, else the code-minimum one; never below the
                # code (review 2026-12-01 #6).
                usual=_default_profiles(target_elev-elev,model,room)
                was,item=(drew.get((level.get('id'),room.get('id'))) for drew in shown)
                if seen and item and usual:
                    usual=_shown_profiles(item,was,usual[-1],proposed[-1][2] if proposed else None)+usual
                for profile in usual:
                    obj,code=_default_stair(model,core,level,elev,room,target,target_elev,target_room,profile)
                    if obj is not None:
                        break
                if obj is None:
                    between=(level,target,(room,target_room));break
                proposed.append((level['index'],room.get('id'),obj))
        if code:
            report['unsupported'].append({'core_id':first.get('core_id'),'room_id':first.get('id'),'code':code})
            if stops is not None and between:
                stops.append((report['unsupported'][-1],*between))
        else:
            plans.extend(proposed)
    if not first_cores:
        report['unsupported'].append({'code':'STAIR_CORE_NOT_DECLARED'})
        if stops is not None:
            low=next((n for n,(level,_) in enumerate(levels) if _cores(model,level)),1)
            stops+=[(report['unsupported'][-1],a[0],b[0],()) for a,b in zip(levels[:low],levels[1:])]
    # Materializing repeated templates must stay inside canonical room limits.
    affected={l['template'] for l,_ in levels if any(p[0]==l['index'] for p in plans)}
    preserve={l['template'] for l in model['levels'] if l.get('kind')=='roof'}
    extra=sum(max(0,sum(l['template']==template for l,_ in levels)-(0 if template in preserve else 1))*len(model['floors'][template]['rooms']) for template in affected)
    if sum(len(f['rooms']) for f in model['floors'].values())+extra>2048:
        plans=[];report['unsupported'].append({'code':'STAIR_INSTANCE_LIMIT_EXCEEDED'})
    if not plans:
        # No geometric authoring occurred: retain geometry references rather
        # than copying a possibly large warehouse merely to add a disclosure.
        out=dict(model);out['meta']={**(model.get('meta') or {}),'acs_stairs':copy.deepcopy(report)}
        return out,report,None
    out=copy.deepcopy(model)
    if plans:
        # Snapshot each source before altering shared instances. Keep its original
        # key for the first physical instance so explicit room selectors survive.
        # A roof can share an authored occupied template. Preserve that source
        # template and make physical occupied variants before adding any object.
        used={l['template']:True for l in out['levels'] if l.get('kind')=='roof'}
        sources=copy.deepcopy(out['floors'])
        affected={l['template'] for l,_ in levels if any(p[0]==l['index'] for p in plans)}
        for level,_ in levels:
            template=level['template']
            if template not in affected:
                continue
            if template in used:
                key=_id(template+'__stairs_'+str(level['index']))
                n=2
                while key in out['floors']:
                    key=_id(template+'__stairs_'+str(level['index'])+'_'+str(n));n+=1
                out['floors'][key]=copy.deepcopy(sources[template]);target_level=next(l for l in out['levels'] if l['index']==level['index'])
                target_level['template']=key;target_level['stair_source_template']=template
                target_level['stair_template_instance']={'schema':'acs.stair-template-instance/1',
                    'source_template':template,'template':key,'level_index':level['index'],
                    'room_mapping':[{'id':r.get('id'),'role':r.get('role')} for r in sources[template]['rooms']]}
            else:
                key=template;used[template]=True
            for index,rid,obj in plans:
                if index==level['index']:
                    room=next(r for r in out['floors'][key]['rooms'] if r['id']==rid)
                    room.setdefault('objects',[]).append(obj)
        report['generated_connections']=len(plans)
        stair_connections(out)
    meta=out.setdefault('meta',{})
    if not isinstance(meta,dict):
        return model,None,'STAIR_MODEL_INVALID'
    meta['acs_stairs']=copy.deepcopy(report)
    return out,report,None


# Why a plan is not drawn with the stairs it holds, by the code of this module's own check: the finding
# had no words, and the customer was told to try other sizes.
_AGAIN = ' اطلب بتعديل مكتوب أن يُرسم الدرج بين الدورين من جديد.'
_FAULTS = {
    'STAIR_CONNECTION_STALE': 'الدرج المرسوم في {a} لم يعد يصل إلى دور فوقه: تغيّرت الأدوار أو ارتفاعاتها بعد رسمه. اطلب بتعديل مكتوب أن يُرسم من جديد، أو أن يُحذف.',
    'STAIR_CORE_ALIGNMENT_CHANGED': 'الدرج المرسوم في {a} لا تقابله غرفة درج في الموضع نفسه من الدور الذي فوقه. اطلب بتعديل مكتوب غرفتي درج متطابقتين في الدورين.',
    'STAIR_CORE_TOO_SMALL': 'الدرج المرسوم في {a} لا تتسع له غرفته. اطلب بتعديل مكتوب توسيع غرفة الدرج في الدورين، أو درجًا أصغر.',
    'STAIR_ENTRY_CHANGED': 'باب غرفة الدرج في {a} أو في الدور الذي فوقه لا يفتح على أول الدرج المرسوم. اطلب بتعديل مكتوب بابًا واحدًا لها في الجدار نفسه من الدورين.',
    'STAIR_ROOF_ACCESS_UNSUPPORTED': 'في السطح درج مرسوم، ولا دور فوقه. اطلب بتعديل مكتوب حذفه.',
}
_FAULT_ELSE = 'الدرج المرسوم في {a} ناقص المقاسات، أو لا يطابق الدورين اللذين يصل بينهما.' + _AGAIN
_FAULT_NOWHERE = 'الدرج المرسوم في المبنى لا يطابق أدواره كما هي الآن. اطلب بتعديل مكتوب أن يُرسم الدرج بين الأدوار من جديد.'


def fault_words(exc, model):
    """A fault of stair_connections, template_scope_aliases or validate_stair_report for the customer."""
    from acs_storey_names import storey_name
    level=getattr(exc,'level',None)
    words=_FAULTS.get(str(exc),_FAULT_ELSE if level else _FAULT_NOWHERE)
    if '{a}' not in words:
        return words
    return words.format(a=storey_name(level,model['levels'])) if level else _FAULT_NOWHERE


# What an edit that changed the storeys, or the stairs ACS drew, says of the stairs, in the version's notes. It stays
# there until the storeys, their stair rooms or their stairs change again (_as_told): then it is said anew if it still holds.
EDIT_LEAD = 'الدرج بعد التعديل: '
_OWN_RISE = 'خارج ما نرسم له درجًا من أنفسنا (من 2.4 إلى 3.6 م)'
_STOPPED = {
    'STAIR_CORE_ALIGNMENT_CHANGED': 'لا يصل درج بين {a} و{b}. اطلب بتعديل مكتوب غرفة درج في الموضع نفسه وبالمقاس نفسه في الدورين.',
    'STAIR_CORE_TOO_SMALL': 'غرفة الدرج بين {a} و{b} أصغر من الدرج الذي نرسمه من أنفسنا، فرُسم فيها درج بقدر ما تتسع. إن أردته أوسع فاطلب توسيع غرفة الدرج في الدورين.',
    'STAIR_ENTRY_UNSUPPORTED': 'باب غرفة الدرج في {a} أو في {b} لا يفتح على أول الدرج الذي نرسمه من أنفسنا، فرُسم الدرج بقدر ما تتسع غرفته. اطلب لغرفة الدرج بابًا واحدًا في الجدار نفسه من الدورين.',
    'STAIR_DEFAULT_RISE_UNSUPPORTED': 'الارتفاع بين {a} و{b} ' + _OWN_RISE + '، فرُسم الدرج بقدر ما تتسع غرفته. راجع ملاحظات الدرج قبل الاعتماد.',
}
_STOPPED['STAIR_CORE_NOT_DECLARED'] = _STOPPED['STAIR_CORE_ALIGNMENT_CHANGED']
# The sheets join two stair rooms of one core wherever they stand (acs_plan_drafting.drawn_room_stairs).
_NOT_ALIGNED = 'لم نرسم من أنفسنا درجًا بين {a} و{b}، إذ ليست غرفة الدرج في الموضع نفسه وبالمقاس نفسه فيهما. اطلب بتعديل مكتوب أن تتطابق في الدورين.'
_STOPPED_ELSE = 'لم نرسم من أنفسنا درجًا بين {a} و{b}، فرُسم بقدر ما تتسع غرفته. راجعه قبل الاعتماد.'
# A core whose stair cannot be drawn somewhere is left to its rooms (_drawn_again): its other stairs are said too.
_REDRAWN = 'أُعيد{also} رسم %s {pairs} بقدر ما تتسع %s، فراجع %s قبل الاعتماد.'
_HOW_MANY = (('الدرج', 'غرفته', 'مقاسه'), ('الدرجين', 'غرفتاهما', 'مقاسيهما'), ('الأدراج', 'غرفها', 'مقاساتها'))
_LEADS_NOWHERE = 'أزلنا الدرج المرسوم في {a} إلى دور فوقه، إذ لم يعد فوقه دور.'
_GOES_ON = 'رُسم {pair} درج مثل الدرج المرسوم تحته، فراجع مقاسه قبل الاعتماد.'
_NOT_REACHED = 'لا يصل درج {pair}.'
_ANOTHER_DOES = '{room} في {a} لا يصل إلى {b}، ويصل إليه درج آخر.'
# The stairs ACS drew again at other measures than they had, or than the edit asked, and those the edit took out.
_ONLY_ONE = 'أبقينا الدرج {pair}، إذ لا يصل بينهما درج غيره.'
# «{stair}»: the stair between those two storeys, or each of them where they have two (_measures_told).
_PUT_BACK = 'أبقينا {stair} {pair} لأن غرفته باقية في المخطط. لحذفه اطلب حذف غرفته من الدورين.'
_NOT_AS_ASKED = '%s {stair} {pair} %s: المقاس المطلوب %s.'
_WHY_NOT = ('لا تتسع له غرفته، أو لا يلتقي ببابيها في الدورين', 'أضيق مما نرسمه من أنفسنا')
_NOW_NARROWER = '{rising} {up} كان %s، ورُسم %s لأن غرفته لا تتسع له كما كان.'
_NOW_WIDER = '{rising} {up} كان %s، ورُسم %s لأنه كان أضيق مما نرسمه من أنفسنا.'
_NOT_AS_SHOWN = 'أصبح {stair} {pair} بعرض %.2f م بعد أن كان %.2f م، واطلب بتعديل مكتوب العرض الذي تريده.'
_LESS_THAN_BESIDE = 'رُسم {stair} {pair} بعرض %.2f م، أضيق من باقي الدرج (%.2f م)، لأن غرفته لا تتسع لأكثر.'


def _own_stair(obj):
    """A stair ACS drew itself (_default_stair), not one of the customer's or the designer's."""
    return (isinstance(obj,dict) and isinstance(obj.get('stair_provenance'),dict)
            and obj['stair_provenance'].get('source')=='system_default')


def _joins(model):
    """The storeys a plan's stairs join, the lowest first: number, height and floor plan. None for a plan with no
    list of storeys to read."""
    try:
        return [(level['index'],elevation,level['template']) for level,elevation in _levels(model)]
    except ValueError:
        return None


def _stair_rooms(model):
    """What ACS's own stairs are drawn from: each storey's stair rooms, the lowest storey first."""
    return [[(r.get('id'),r.get('core_id'),r.get('rect'),r.get('doors')) for r in _cores(model,level)] for level,_ in _levels(model)]


def _as_told(model):
    """What the notes of an edit on the stairs (EDIT_LEAD) speak of: the storeys, their stair rooms and their stairs."""
    return _joins(model),_stair_rooms(model),[o for level,_ in _levels(model) for r in model['floors'][level['template']]['rooms']
                                              for o in r.get('objects') or [] if o.get('form')=='u_return' or _stair_object(o)]


def _own_joins(model):
    """[(storey, the one above it, stair room)] that a stair of ACS's own joins."""
    levels=[level for level,_ in _levels(model)]
    return [(low,over,room) for low,over in zip(levels,levels[1:]) for room in _cores(model,low)
            if any(_own_stair(o) for o in room.get('objects') or [])]


def _pair(low, over, model):
    """«بين الدور الأرضي والدور الأول»: two storeys as every note of this module calls them."""
    from acs_storey_names import storey_name
    return 'بين %s و%s'%(storey_name(low,model['levels']),storey_name(over,model['levels']))


def _drew(plan):
    """{(id of a storey, id of its stair room): the stair ACS drew up from it}."""
    if _joins(plan) is None:
        return {}
    return {(low.get('id'),room.get('id')):next(o for o in room['objects'] if _own_stair(o)) for low,_,room in _own_joins(plan)}


def _drawn_up(model):
    """{(number of a storey, id of its stair room)} a stair goes up from, whoever drew it: one held as an object, or one
    the sheets draw in its room. The review too goes on where the sheets of a plan cannot be read (stair_review)."""
    from acs_plan_drafting import drawn_room_stairs
    up={(level['index'],room.get('id')) for level,_ in _levels(model)[:-1] for room in _cores(model,level) if _any_stair(room)}
    try:
        return up | {(level.get('index'),room.get('id')) for level,room,item,_ in drawn_room_stairs(model)
                     if item and room and (item.get('connects') or {}).get('above') is not None}
    except Exception:
        return up


def _renamed(before, model, told):
    """The notes ``told`` of a plan whose storeys kept their places, with the names the storeys have now."""
    from acs_storey_names import storey_name
    now={storey_name(was,before['levels']):storey_name(level,model['levels']) for (was,_),(level,_) in zip(_levels(before),_levels(model))}
    names=re.compile(r'(?:(?<!\w)|(?<=\sو))(?:%s)(?!\w)'%'|'.join(re.escape(n) for n in sorted(now,key=len,reverse=True)))
    return [EDIT_LEAD+names.sub(lambda name:now[name.group()],note[len(EDIT_LEAD):]) for note in told]


def _holds(model):
    """ACS's own stairs fit the storeys and their report, and none of them shares its room with one the reply drew."""
    try:
        template_scope_aliases(model); validate_stair_report(model)
    except ValueError:
        return False
    return not any(o.get('form')=='u_return' and not _own_stair(o) for _,_,room in _own_joins(model) for o in room['objects'])


def _stops_told(model, stops, was, up, notes, more):
    """``notes`` with what is said of the storeys ACS's stair stops between (``stops``), and of the stairs it had drawn
    (``was``, _drew) that are drawn from their rooms now: only what the sheets show (``up``, _drawn_up). Where another
    stair joins the two storeys, the one that stops is named, and nothing is asked (26 Dec 2026)."""
    from acs_storey_names import storey_name
    name=lambda level:storey_name(level,model['levels']); spoken=[]; redrawn=[]; notes=list(notes)

    def ends(low, over, room, words):
        """``words``, unless another stair goes up between the two storeys: then where this one ends, if one was there."""
        if not any(n==low['index'] and r!=(room or {}).get('id') for n,r in up):
            notes.append(words)
        elif room:
            notes.append(_ANOTHER_DOES.format(room=room.get('name') or 'الدرج',a=name(low),b=name(over)))
    for row,low,over,rooms in stops:
        pair=_pair(low,over,model)
        if any(pair in note for note in more):
            continue
        spoken.append(pair); two=len(rooms)==2; not_reached=_NOT_REACHED.format(pair=pair)+_AGAIN
        walls={d.get('edge') for r in rooms for d in r.get('doors') or [] if isinstance(d,dict)}
        code='STAIR_ENTRY_UNSUPPORTED' if two and len(walls)>1 else row['code']     # two doors, before a wider room
        drawn=any((low['index'],room.get('id')) in up for room in rooms[:1])
        words=(_NOT_ALIGNED if drawn and not two else _STOPPED.get(code,_STOPPED_ELSE)).format(a=name(low),b=name(over))
        if drawn:
            notes.append(words)
        else:
            ends(low,over,rooms[0] if rooms else None,not_reached if two else words)
    levels=[level for level,_ in _levels(model)]
    for low,over in zip(levels,levels[1:]):
        for room in _cores(model,low):
            pair=_pair(low,over,model)
            if (low.get('id'),room.get('id')) not in was or _any_stair(room) or pair in spoken:
                continue
            if (low['index'],room.get('id')) in up:
                redrawn.append(pair)
            else:
                ends(low,over,room,_NOT_REACHED.format(pair=pair)+_AGAIN)
    notes=list(dict.fromkeys(notes))                        # each two storeys once, whatever stairs join them
    for n,words in enumerate(_HOW_MANY,1):
        pairs='، و'.join(pair for pair in dict.fromkeys(redrawn) if min(redrawn.count(pair),len(_HOW_MANY))==n)
        if pairs:
            notes[-1:]=[' '.join(notes[-1:]+[(_REDRAWN%words).format(also=' أيضًا' if notes else '',pairs=pairs)])]
    return notes


def _measures_told(before, model, had, up, shown):
    """What an edit says of the stairs ACS drew again (``had``, as _drawn_again's): one the reply took out, and a measure
    that is not the one the reply gave it, or not the one it had, or the width the sheets drew it at in its room
    (``shown``, as with_default_stairs'). ``up``: _drawn_up of ``model``."""
    from acs_storey_names import storey_name
    now,was=had; said={}; ids=[level.get('id') for level,_ in _levels(before)] if _joins(before) is not None else []
    rows=[(low,over,room.get('id'),next(o for o in room['objects'] if _own_stair(o))) for low,over,room in _own_joins(model)]
    less=lambda a,b:(a[1],a[0])<(b[1],b[0])
    size=lambda v,other:'بعرض %.2f م'%v[1]+(' وعمق درجة %.2f م'%v[0] if abs(v[1]-other[1])<EPS else '')
    for low,over,room,obj in rows:
        key=(low.get('id'),room); got=_sizes(obj); pair=_pair(low,over,model)
        old=_sizes(was.get(key) or {}); asked=_sizes(now[key]) if key in now else old
        beside=[_sizes(o) for a,b,_,o in rows if (a is over or b is low)
                and o['stair_provenance'].get('core_id')==obj['stair_provenance'].get('core_id')]
        if key in was and key not in now and (low.get('id'),over.get('id')) in zip(ids,ids[1:]):
            said.setdefault(_PUT_BACK if any(n==low['index'] and r!=room for n,r in up) else _ONLY_ONE,[]).append((pair,low))
        if asked!=old:
            words=None if got==asked else _NOT_AS_ASKED%('بقي' if got==old else 'رُسم',size(got,asked or got),_WHY_NOT[bool(asked and less(asked,got))])
        elif old:
            words=None if all(abs(a-b)<EPS for a,b in zip(got[:2],old)) else (
                _NOW_NARROWER if less(got,old) else _NOW_WIDER)%(size(old,got),size(got,old))
        elif key in shown[0]:
            wide,wish=(item['flight_width_m'] if item and (n or 'flight_width_m' in item['stated']) else None
                       for item,n in ((shown[0][key],1),(shown[1].get(key),0)))
            if wish is None or abs(wish-wide)<EPS:
                words=None if abs(got[1]-wide)<.01 else _NOT_AS_SHOWN%(got[1],wide)
            else:                                           # a width the edit gives the room itself («stair») goes first
                words=None if abs(got[1]-wish)<EPS else _NOT_AS_ASKED%('رُسم','بعرض %.2f م'%got[1],_WHY_NOT[wish<got[1]])
        else:
            words=next((_LESS_THAN_BESIDE%(got[1],v[1]) for v in beside if got[1]<v[1]-EPS),None)
        if words:
            said.setdefault(words,[]).append((pair,low))
    names=lambda rows,joint,name:joint.join(dict.fromkeys(name(*row) for row in rows))
    two=lambda rows:len({pair for pair,_ in rows})<len(rows)                # two stair rooms between the same storeys
    return [words.format(stair='كل درج' if two(rows) else 'الدرج',rising='كل درج صاعد' if two(rows) else 'الدرج الصاعد',
                         pair=names(rows,'، و',lambda pair,_:pair),
                         up=names(rows,' و',lambda _,low:'من '+storey_name(low,model['levels']))) for words,rows in said.items()]


def _cars_alone(level, model):
    """A basement for cars, entered by a ramp of its own: no stair room is asked of it (acs_plan_bridge._core_breaks)."""
    from acs_residential_access import driven_in
    from acs_storey_names import street_index
    return level['index']<street_index(model['levels']) and driven_in(model['floors'][level['template']]['rooms'])


def _instances_as_they_stand(model):
    """The record of each floor plan copied from another for its stair (template_scope_aliases), of the storeys
    as they are now: a storey whose source is gone, or whose rooms are no longer its source's, is a floor of its own."""
    levels=model['levels']; plain={l.get('template') for l in levels if 'stair_source_template' not in l}
    rooms=lambda key:[{'id':r.get('id'),'role':r.get('role')} for r in model['floors'][key]['rooms']]
    for level in levels:
        source=level.pop('stair_source_template',None); record=level.pop('stair_template_instance',None); key=level.get('template')
        if (isinstance(record,dict) and source in plain and key not in plain and source in model['floors'] and key in model['floors']
                and sum(l.get('template')==key for l in levels)==1 and rooms(key)==rooms(source)):
            level['stair_source_template']=source
            level['stair_template_instance']=dict(record,source_template=source,template=key,level_index=level.get('index'),
                                                  room_mapping=rooms(source))


def _follow_their_storey(model):
    """A stair the customer or the designer drew keeps its room and its form, and joins its storey, as it is now
    counted, to the one now above it. Returns what is said of one that leads nowhere any more."""
    from acs_storey_names import storey_name
    levels=_levels(model); notes=[]
    for (level,elevation),over in zip(levels,levels[1:]+[None]):
        if sum(l['template']==level['template'] for l,_ in levels)>1:
            continue                                        # a floor two storeys share holds no such stair
        for room in model['floors'][level['template']]['rooms']:
            for obj in list(room.get('objects') or []):
                if obj.get('form')!='u_return' or _own_stair(obj) or not isinstance(obj.get('stair'),dict):
                    continue
                if over is None:
                    room['objects'].remove(obj); notes.append(_LEADS_NOWHERE.format(a=storey_name(level,model['levels'])))
                    continue
                obj['stair'].update(source_level_index=level['index'],source_elevation_m=elevation,
                                    target_level_index=over[0]['index'],target_elevation_m=over[1])
                if _number(obj.get('h')) and abs(obj['h']-(over[1]-elevation))>EPS:
                    obj['h']=_q(over[1]-elevation)          # the review measures its risers
    return notes


def _goes_on_up(before, model, told):
    """The stair the customer or the designer drew goes on up between two storeys an edit put one over the other, where
    it arrives in the lower one and none leaves it: the sheets draw no other stair in that room (acs_plan_drafting.
    _more_stairs), and nobody was told that the storey over it has none (26 Dec 2026). Two storeys the plan had so
    before are left as they are, unless a note of ``told`` says so of them. Returns what is said of it."""
    try:
        stair_connections(model)
        ids=[level.get('id') for level,_ in _levels(before)]
    except ValueError:
        return []                                           # a stair already wrong: its own check says why
    had=set(zip(ids,ids[1:])); levels=_levels(model); joined=_joined(model); notes=[]
    for (low,_),(level,elevation),(over,top) in zip(levels,levels[1:],levels[2:]):
        pair=_pair(level,over,model)
        if None in ids or (level.get('id'),over.get('id')) in had and not any(_NOT_REACHED.format(pair=pair) in note for note in told):
            continue
        drew=stuck=False
        for room in _cores(model,low):
            here=_stair_above(joined,low['template'],room,level['template'])
            drawn=[o for o in room.get('objects') or [] if o.get('form')=='u_return' and not _own_stair(o)]
            if (not drawn or here is None or _stair_above(joined,level['template'],here,over['template']) is None
                    or any(o.get('form')=='u_return' or _stair_object(o) for o in here.get('objects') or [])):
                continue
            obj=copy.deepcopy(drawn[0]); obj.pop('stair_provenance',None)
            obj.update(id=_id('stairs_%s_%d_%d'%(here.get('id'),level['index'],over['index'])),h=_q(top-elevation))
            obj['stair'].update(source_level_index=level['index'],source_elevation_m=elevation,
                                target_level_index=over['index'],target_elevation_m=top)
            kept=here.get('objects') or []; here['objects']=[*kept,obj]
            try:
                stair_connections(model); drew=True
            except ValueError:
                here['objects']=kept; stuck=True
        if drew:
            notes.append(_GOES_ON.format(pair=pair))
        elif stuck and all(n!=level['index'] for n,_ in _drawn_up(model)):
            notes.append(_NOT_REACHED.format(pair=pair)+_AGAIN)
    return notes


def _noted(model, notes):
    """``model`` with what an edit says of its stairs in the version's notes."""
    if notes:
        meta=model.setdefault('meta',{}); said=meta.get('assumptions')
        meta['assumptions']=(said if isinstance(said,list) else [])+[EDIT_LEAD+note for note in dict.fromkeys(notes)]
    return model


def redraw_stairs(before, model):
    """``model``, the plan a written edit made of ``before``, with the stairs of the storeys it has now. The one
    place that does it, after the storeys have their final numbers (acs_understand.edited).

    A stair ACS drew itself says the number and the height of its storey and of the next one, and its report counts
    them; the storeys were counted again and it was not, so every written edit that took a storey away, or put one
    between two, was refused after it was paid for, and one that added a storey on top left it with no stair (26 Dec
    2026). ACS's own stairs are taken out and drawn again, each by the measures it had or the edit gave it (_drawn_again);
    one the customer or the designer drew stays, follows its storey, and goes on up to one put over it (_goes_on_up). An
    edit that changes the stair rooms where ACS could draw no stair of its own is drawn for again, and kept when it takes
    more. ``model`` itself where the storeys are the ones the plan had and ACS's own stairs still hold: not a letter of
    it changes."""
    if not _shape_valid(model) or not _shape_valid(before):
        return model
    own='acs_stairs' in (before.get('meta') or {}); joins=_joins(model)
    known=before['meta']['acs_stairs'] if own else None
    known=known.get('unsupported') if isinstance(known,dict) else None
    same=joins==_joins(before); said=(model.get('meta') or {}).get('assumptions')
    is_note=lambda a:isinstance(a,str) and a.startswith(EDIT_LEAD)
    told=[a for a in said if is_note(a)] if isinstance(said,list) else []; stands=True
    if told and joins is not None:
        told=_renamed(before,model,told) if same else told; stands=same and _as_told(before)==_as_told(model)
        left=iter(told); model['meta']['assumptions']=[next(left) if is_note(a) else a for a in said if stands or not is_note(a)]
    if not _uses_stair_contract(before) or joins is None or same and own and not _holds(before):
        return model
    if same and not own:
        return model if stands else _noted(model,_goes_on_up(before,model,told))
    kept=model if same and _holds(model) else None
    if kept is not None:
        if not known or _stair_rooms(before)==_stair_rooms(model):
            return model
        model=copy.deepcopy(model)
    was=_drew(before); had=(_drew(model),was); notes=_follow_their_storey(model)
    if not own:
        return _noted(model,notes+_goes_on_up(before,model,told))
    for floor in model['floors'].values():
        for room in floor['rooms']:
            if any(_own_stair(o) for o in room.get('objects') or []):
                room['objects']=[o for o in room['objects'] if not _own_stair(o)]
    _instances_as_they_stand(model)
    (model.get('meta') or {}).pop('acs_stairs',None)
    stops=[]; shown=_shown(before),_shown(model)
    try:
        model=with_default_stairs(model,stops,had,shown)[0]
    except ValueError:
        return _noted(model,notes+_goes_on_up(before,model,told))           # a stair that is not ACS's: its own check says why
    if kept is not None and len(_own_joins(model))<=len(_own_joins(kept)):
        if not told:
            return kept
        model=kept; notes=[]; was={}
    more=_goes_on_up(before,model,told); up=_drawn_up(model)
    # Not one ACS could not draw before the edit either, nor one a basement for cars does not need.
    stops=[(row,low,*rest) for row,low,*rest in stops if (told or row not in (known or []))
           and not (row['code']=='STAIR_CORE_NOT_DECLARED' and _cars_alone(low,model))]
    notes=_stops_told(model,stops,was,up,notes,more)
    if model is not kept:
        notes+=_measures_told(before,model,had,up,shown)
    return _noted(model,notes+more)
