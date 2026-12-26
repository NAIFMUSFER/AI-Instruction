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
                rc=room.get('rect'); wall=model.get('wall_t')
                if not isinstance(rc,list) or len(rc)!=4 or any(not _number(v) for v in rc) or not _number(wall) or wall<=0:
                    raise ValueError('STAIR_CORE_DIMENSION_NOT_SPECIFIED')
                box=_world_rect([-obj['w']/2,-obj['d']/2,obj['w'],obj['d']],obj,room)
                if box[0]<rc[0]+wall/2-EPS or box[1]<rc[1]+wall/2-EPS or box[0]+box[2]>rc[0]+rc[2]-wall/2+EPS or box[1]+box[3]>rc[1]+rc[3]-wall/2+EPS:
                    raise ValueError('STAIR_CORE_TOO_SMALL')
                arrival=_world_rect(geometry['arrival'],obj,room)
                if not all(_entry_matches(r,arrival,obj['rot'],wall,_apart(room,r)) for r in (room,upper)):
                    raise ValueError('STAIR_ENTRY_CHANGED')
                out.append({'source_level_index':level['index'],'target_level_index':target[0]['index'],
                    'room_id':room.get('id'),'target_room_id':upper.get('id'),
                    'core_id':room.get('core_id'),'source_object_id':obj.get('id'), 'object':obj,
                    'opening':_world_rect(geometry['opening'],obj,room),
                    'arrival':arrival})
    return out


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
    n,tread,flight,entry,mid=profile
    gap=.1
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


def with_default_stairs(model, stops=None):
    """Author defaults only at a fresh-generation boundary, or for the storeys a written edit
    leaves (redraw_stairs); return (model, report, reason).

    Whole core chains are admitted together so unsupported intermediate geometry
    cannot leave a falsely continuous connection. Authored objects are retained.
    ``stops``, a list, receives (row of the report, level below, level above, their rooms) for each
    chain that ended between two storeys: the report itself says no storey (its twin stairs.mjs).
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
    first_cores=_cores(model,levels[0][0]); plans=[]; joined=_joined(model)
    for first in first_cores:
        core=next((c for c,r in joined.get(levels[0][0]['template'],{}).items() if r is first),None)
        code='STAIR_CORE_ID_NOT_SPECIFIED' if core is not None and len(core)>160 else None; chain=[]; between=None
        for level,elev in levels:
            room=_stair_above(joined,chain[-1][0]['template'],chain[-1][2],level['template']) if chain else first
            if core is None or room is None:
                code=code or 'STAIR_CORE_ALIGNMENT_CHANGED'; between=(chain[-1][0],level,()) if chain else None;break
            chain.append((level,elev,room))
            if any(isinstance(o,dict) and (o.get('form')=='u_return' or _stair_object(o))
                for o in (room.get('objects') or [])):
                code=code or 'STAIR_AUTHORED_GEOMETRY_PRESERVED'
        proposed=[]
        if not code:
            for (level,elev,room),(target,target_elev,target_room) in zip(chain,chain[1:]):
                obj=None
                # A stair several dwellings share at its planning width, then a comfortable
                # stair, when it fits its core, else the code-minimum one; never below the
                # code (review 2026-12-01 #6).
                for profile in _default_profiles(target_elev-elev,model,room):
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
            stops.append((report['unsupported'][-1],levels[0][0],levels[1][0],()))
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


# What an edit that changed the storeys says of their stairs, in the version's notes. It stays there until the
# storeys, their stair rooms or their stairs change again (_as_told): then it is said anew if it still holds.
EDIT_LEAD = 'الدرج بعد تعديل الأدوار: '
_OWN_RISE = 'خارج ما نرسم له درجًا من أنفسنا (من 2.4 إلى 3.6 م)'
_STOPPED = {
    'STAIR_CORE_ALIGNMENT_CHANGED': 'لا يصل درج بين {a} و{b}. اطلب بتعديل مكتوب غرفة درج في الموضع نفسه وبالمقاس نفسه في الدورين.',
    'STAIR_CORE_TOO_SMALL': 'غرفة الدرج بين {a} و{b} أصغر من الدرج الذي نرسمه من أنفسنا، فرُسم فيها درج بقدر ما تتسع. إن أردته أوسع فاطلب توسيع غرفة الدرج في الدورين.',
    'STAIR_ENTRY_UNSUPPORTED': 'باب غرفة الدرج في {a} أو في {b} لا يفتح على أول الدرج الذي نرسمه من أنفسنا، فرُسم الدرج بقدر ما تتسع غرفته. اطلب لغرفة الدرج بابًا واحدًا في الجدار نفسه من الدورين.',
    'STAIR_DEFAULT_RISE_UNSUPPORTED': 'الارتفاع بين {a} و{b} ' + _OWN_RISE + '، فرُسم الدرج بقدر ما تتسع غرفته. راجع ملاحظات الدرج قبل الاعتماد.',
}
_STOPPED['STAIR_CORE_NOT_DECLARED'] = _STOPPED['STAIR_CORE_ALIGNMENT_CHANGED']
_STOPPED_ELSE = 'لم نرسم من أنفسنا درجًا بين {a} و{b}، فرُسم بقدر ما تتسع غرفته. راجعه قبل الاعتماد.'
# One stop leaves the whole core without ACS's stairs (with_default_stairs): the sheets then draw each of its storeys'
# stair from its room, and a room a stair arrives in from below is given no second one (acs_plan_drafting._more_stairs),
# so the lower stairs are not kept beside it: they are said.
_REDRAWN = 'أُعيد{also} رسم الدرج {pairs} بقدر ما تتسع غرفته، فراجع مقاسه قبل الاعتماد.'
_LEADS_NOWHERE = 'أزلنا الدرج المرسوم في {a} إلى دور فوقه، إذ لم يعد فوقه دور.'
_GOES_ON = 'رُسم {pair} درج مثل الدرج المرسوم تحته، فراجع مقاسه قبل الاعتماد.'
_NOT_REACHED = 'لا يصل درج {pair}.'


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


def _drawn_from_rooms(before, model):
    """The storeys, two by two, that ACS's own stair joined in ``before`` and whose stair room has none now."""
    ids=lambda rows:[(low.get('id'),over.get('id'),room.get('id')) for low,over,room in rows]
    had,has=ids(_own_joins(before)),ids(_own_joins(model)); levels=[level for level,_ in _levels(model)]
    return list(dict.fromkeys(_pair(low,over,model) for low,over in zip(levels,levels[1:]) for room in _cores(model,low)
                              for key in ids([(low,over,room)]) if key in had and key not in has))


def _renamed(before, model, told):
    """The notes ``told`` of a plan whose storeys kept their places, with the names the storeys have now."""
    from acs_storey_names import storey_name
    now={storey_name(was,before['levels']):storey_name(level,model['levels']) for (was,_),(level,_) in zip(_levels(before),_levels(model))}
    names=re.compile(r'(?:(?<!\w)|(?<=\sو))(?:%s)(?!\w)'%'|'.join(re.escape(n) for n in sorted(now,key=len,reverse=True)))
    return [EDIT_LEAD+names.sub(lambda name:now[name.group()],note[len(EDIT_LEAD):]) for note in told]


def _holds(model):
    try:
        template_scope_aliases(model); validate_stair_report(model)
        return True
    except ValueError:
        return False


def _drawn_again(before, model, stops):
    """``model`` with ACS's own stairs (with_default_stairs). Where ``before`` had some, a basement with no stair room,
    for cars above all, is left out of their core: it took the stairs of every storey over it away (26 Dec 2026)."""
    rows=[level for level,_ in _levels(model)]
    low=next((n for n,level in enumerate(rows) if _cores(model,level)),0)
    if not low or len(rows)-low<2 or _joins(before) is None or not _own_joins(before):
        return with_default_stairs(model,stops)[0]
    under=lambda level:any(level is row for row in rows[:low])
    out=with_default_stairs(dict(model,levels=[l for l in model['levels'] if not under(l)]),stops)[0]
    none={'code':'STAIR_CORE_NOT_DECLARED'}; over=iter(out['levels'])
    stops[:0]=[(none,a,b,()) for a,b in zip(rows[:low],rows[1:])]
    if 'acs_stairs' in (out.get('meta') or {}):
        out['meta']['acs_stairs']['unsupported'].insert(0,none)     # a stair room given to it later is drawn for
    return dict(out,levels=[l if under(l) else next(over) for l in model['levels']])


def _as_they_were(before, model):
    """``model`` with ACS's own stairs of a core as ``before`` had them, where every one of them joins the same two
    storeys at the same heights: an older plan's have other widths than ACS draws now. A core with a stair more is
    drawn whole, or the new flight would start off the landing the old one ends on."""
    own=lambda plan:[(room,o) for _,_,room in _own_joins(plan) for o in room['objects'] if _own_stair(o) and isinstance(o.get('stair'),dict)]
    joins=lambda o:[o['stair'].get(k) for k in ('source_level_index','source_elevation_m','target_level_index','target_elevation_m')]+[
        o['stair_provenance'].get('source_room_id')]
    core=lambda o:o['stair_provenance'].get('core_id')
    had=[(joins(o),o) for _,o in own(before)]; out=copy.deepcopy(model); rows=own(out)
    more={core(o) for _,o in rows if joins(o) not in [at for at,_ in had]}
    for room,o in rows:
        if core(o) not in more:
            room['objects'][room['objects'].index(o)]=copy.deepcopy(next(old for at,old in had if at==joins(o)))
    return out if _holds(out) else model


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
        elif stuck and all(c['source_level_index']!=level['index'] for c in stair_connections(model)):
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
    2026). ACS's own stairs are taken out and drawn again by with_default_stairs, as for a new plan; one the customer
    or the designer drew stays, follows its storey, and goes on up to one put over it (_goes_on_up). An edit that changes the stair rooms where ACS could draw no
    stair of its own is drawn for again, and kept when it takes more. ``model`` itself where the storeys are the ones
    the plan had and ACS's own stairs still hold: not a letter of it changes."""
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
    from acs_storey_names import storey_name
    notes=_follow_their_storey(model)
    if own:
        for floor in model['floors'].values():
            for room in floor['rooms']:
                if any(_own_stair(o) for o in room.get('objects') or []):
                    room['objects']=[o for o in room['objects'] if not _own_stair(o)]
        _instances_as_they_stand(model)
        (model.get('meta') or {}).pop('acs_stairs',None)
        stops=[]; redrawn=[]
        try:
            model=_drawn_again(before,model,stops)
            if _joins(before) is not None:
                model=_as_they_were(before,model); redrawn=_drawn_from_rooms(before,model)
        except ValueError:
            stops=[]                                        # a stair that is not ACS's: its own check says why
        if kept is not None and len(_own_joins(model))<=len(_own_joins(kept)):
            if not told:
                return kept
            model=kept; redrawn=[]; notes=[]
        for row,below,above,rooms in stops:
            if row in (known or []) and not told or row['code']=='STAIR_CORE_NOT_DECLARED' and _cars_alone(below,model):
                continue                                    # one ACS could not draw before the edit either, or none is needed
            walls={d.get('edge') for r in rooms for d in r.get('doors') or [] if isinstance(d,dict)}
            code='STAIR_ENTRY_UNSUPPORTED' if len(walls)>1 else row['code']     # two doors, before a wider room
            notes.append(_STOPPED.get(code,_STOPPED_ELSE).format(
                a=storey_name(below,model['levels']),b=storey_name(above,model['levels'])))
            redrawn=[pair for pair in redrawn if pair!=_pair(below,above,model)]        # the note says it of these two
        if redrawn:
            notes[-1:]=[' '.join(notes[-1:]+[_REDRAWN.format(also=' أيضًا' if notes else '',pairs='، و'.join(redrawn))])]
    return _noted(model,notes+_goes_on_up(before,model,told))
