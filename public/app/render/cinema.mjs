/* The composed shots of the cinematic tour (owner, 2026-12-23: the 3D seen as a film is shot).

   Each shot is a camera with a longer lens than the free view, placed where a photographer would
   stand, and one slow move. Planned from the building, the furniture shown and the box of what is
   drawn; nothing here draws, and nothing in the model, the plan or a file changes. */
import * as THREE from 'three';

const rad=THREE.MathUtils.degToRad,deg=THREE.MathUtils.radToDeg;
export const LENS={outside:30,above:34,room:44,hall:40};   // upright angle of view, degrees, on a wide picture
const WIDEST=74;                                  // an upright phone's lens inside a room, at most
const SIDE_MIN=46;                                // and what a room's shot shows across, at least
export const TIMES={move:6.5,hold:3,fade:.45};    // seconds
const LOW_SUN={height:20,turn:-.62};                // degrees up, and radians round from the front
// How far the light is that of late afternoon (0 day, 1 low sun): read by the sky and ground
// (render/outdoors.mjs) and by the light (render/studio-light.mjs). Set only while the tour is on.
export const GOLDEN={value:0};
const EYE=1.35;                                   // rooms are photographed from below eye level

/* The lens for a picture this wide: a narrow one opens up until a room can still be read. */
export function lensFor(kind,aspect){
  const lens=LENS[kind];
  return kind==='outside'||kind==='above'?lens:Math.min(WIDEST,Math.max(lens,deg(2*Math.atan(Math.tan(rad(SIDE_MIN/2))/Math.max(.2,aspect)))));
}
const turnOf=side=>({N:0,E:-Math.PI/2,S:Math.PI,W:Math.PI/2}[side]||0);
const cornersOf=box=>[0,1,2,3,4,5,6,7].map(k=>new THREE.Vector3(k&1?box.max.x:box.min.x,k&2?box.max.y:box.min.y,k&4?box.max.z:box.min.z));

/* Where a camera that looks level (its uprights stay upright) stands to hold the whole box, seen
   from `way` at the height `eye`: how far, where it aims, and how much of the picture's height it
   is raised (a view camera's rise). */
export function levelFrame(box,way,eye,lens,aspect,room=1.08){
  const corners=cornersOf(box),middle=box.getCenter(new THREE.Vector3()).setY(eye),back=new THREE.Vector3(way.x,0,way.z).normalize();
  const right=new THREE.Vector3(-back.z,0,back.x),high=Math.tan(rad(lens/2)),wide=high*aspect;
  const look=far=>{
    let left=Infinity,over=-Infinity,low=Infinity,top=-Infinity,near=Infinity;
    for(const c of corners){
      const v=c.clone().sub(middle),z=far-v.dot(back);near=Math.min(near,z);if(z<.5)continue;
      left=Math.min(left,v.dot(right)/z);over=Math.max(over,v.dot(right)/z);low=Math.min(low,v.y/z);top=Math.max(top,v.y/z);
    }
    return {left,over,low,top,fits:near>=.5&&Math.max(-left,over)*room<=wide&&(top-low)*room<=2*high};
  };
  let a=.5,b=2000;for(let k=0;k<40;k++){const m=(a+b)/2;if(look(m).fits)b=m;else a=m;}
  const seen=look(b);
  return {position:middle.clone().addScaledVector(back,b),target:middle,rise:(seen.low+seen.top)/2/(2*high),foot:seen.low/(2*high)};
}

/* The building from its street, across one corner and low, and once from above, coming down. */
export function outsideShots(box,{side='N',ground=0,aspect=1.6,eye=1.7}={}){
  const up=new THREE.Vector3(0,1,0),lens=lensFor('outside',aspect);
  // A single storey stands behind its own wall: it is seen from over the wall, as from a crane.
  // On an upright phone from higher still, so its courtyard and roofs fill the tall picture.
  const upright=aspect<1,height=box.max.y-ground,low=height<6,stand=low?height*(upright?3.4:1.75):eye;
  // An upright phone comes closer: the front fills the picture and runs out of it at the sides.
  // A low building stands in the lower part of the picture, its foot a quarter of the way up: the
  // rest is sky, not bare ground.
  const street=(turn,near)=>{
    const f=levelFrame(box,new THREE.Vector3(Math.sin(turn),0,-Math.cos(turn)).applyAxisAngle(up,turnOf(side)),ground+stand,lens,aspect,upright?near*(low?.5:.6):near);
    f.rise=Math.max(f.rise,f.foot+.25);return f;
  };
  const above=(turn,rise,near)=>{
    const target=box.getCenter(new THREE.Vector3()),way=new THREE.Vector3(Math.sin(turn),rise,-Math.cos(turn)).applyAxisAngle(up,turnOf(side)).normalize();
    const r=box.getBoundingSphere(new THREE.Sphere()).radius,half=rad(LENS.above/2),narrow=Math.min(half,Math.atan(Math.tan(half)*aspect));
    return {position:target.clone().addScaledVector(way,r/Math.sin(narrow)*near),target,rise:0};
  };
  // A long building (a warehouse and its docks) would stand far off as a thin strip: it is seen from
  // its yard, a part of its front, and whole from above.
  const turn=turnOf(side),alongX=side==='N'||side==='S'||!'EW'.includes(side),long=alongX?box.max.x-box.min.x:box.max.z-box.min.z,yard=[];
  if(long>45){
    const part=box.clone(),k=alongX?'x':'z',deep=alongX?'z':'x',mid=(box.min[k]+box.max[k])/2+long*.2;
    part.min[k]=mid-13;part.max[k]=mid+13;
    if(side==='S'||side==='E')part.min[deep]=part.max[deep]-1;else part.max[deep]=part.min[deep]+1;
    const pose=(a,near)=>levelFrame(part,new THREE.Vector3(Math.sin(a),0,-Math.cos(a)).applyAxisAngle(up,turn),ground+2.6,lens,aspect,near);
    yard.push({name:'yard',kind:'outside',lens,from:pose(.95,1),to:pose(.7,.86)});
  }
  return [
    ...(yard.length?yard:[{name:'street',kind:'outside',lens,from:street(.8,1.12),to:street(.46,1.02)}]),
    {name:'above',kind:'above',lens:LENS.above,from:above(-.75,.8,1.02),to:above(-.42,.55,.92)},
  ];
}

// What a room is photographed for, the first of these that stands in it.
const SUBJECT=['bed','sofa','majlis','dining','kitchen_run','desk'];
const subjectRank=kind=>{const k=String(kind||'');const i=SUBJECT.findIndex(s=>k===s||k.startsWith(s));return i<0?99:i;};
const ROOMS=[[/majlis|sitting|lounge/],[/living/],[/dining/],[/master/,/bedroom/],[/kitchen/],[/office|meeting|reception|lobby/]];
const ROOMY=12,NARROW=2.9;   // m² and m: less than this has no place to stand back in

/* One room as it is photographed: from the edge of its floor, across a corner, toward its main
   piece, with the most of the other pieces in the picture and nothing close before the lens. */
export function roomShot(room,{base=0,height=3,pieces=[],aspect=1.6,kind='room'}={}){
  const [x,z,w,d]=room.rect||[];
  if(![x,z,w,d].every(Number.isFinite)||w<2.4||d<2.4)return null;
  // a small room asks for a wider lens, within what still draws it true
  const lens=Math.max(lensFor(kind,aspect),Math.min(56,44+Math.max(0,5-Math.hypot(w,d)*.72)*6)),across=2*Math.atan(Math.tan(rad(lens/2))*aspect);
  const inside=pieces.filter(p=>{const cx=(p.minX+p.maxX)/2,cz=(p.minZ+p.maxZ)/2;return cx>x&&cx<x+w&&cz>z&&cz<z+d;});
  const standing=inside.filter(p=>(p.maxY??1)-(p.minY??0)>.25&&(p.minY??0)-base<1.6);
  const main=[...standing].sort((a,b)=>subjectRank(a.kind)-subjectRank(b.kind)||(b.maxX-b.minX)*(b.maxZ-b.minZ)-(a.maxX-a.minX)*(a.maxZ-a.minZ))[0];
  const middle=p=>[(p.minX+p.maxX)/2,(p.minZ+p.maxZ)/2];
  const aim=main?middle(main):[x+w/2,z+d/2];
  const blocked=(px,pz,gap)=>standing.some(p=>px>p.minX-gap&&px<p.maxX+gap&&pz>p.minZ-gap&&pz<p.maxZ+gap);
  let best=null;
  for(let gx=x+.3;gx<=x+w-.3+1e-9;gx+=.25)for(let gz=z+.3;gz<=z+d-.3+1e-9;gz+=.25){
    const edge=Math.min(gx-x,x+w-gx,gz-z,z+d-gz);
    if(edge>.8||blocked(gx,gz,.3))continue;
    const vx=aim[0]-gx,vz=aim[1]-gz,far=Math.hypot(vx,vz);
    if(far<1.8)continue;
    const heading=Math.atan2(vz,vx);
    let seen=0;
    for(const p of standing){
      const [cx,cz]=middle(p),off=Math.abs(Math.atan2(Math.sin(Math.atan2(cz-gz,cx-gx)-heading),Math.cos(Math.atan2(cz-gz,cx-gx)-heading)));
      if(off<across/2&&Math.hypot(cx-gx,cz-gz)>1.2)seen+=Math.min(1.2,(p.maxX-p.minX)*(p.maxZ-p.minZ));
    }
    // the first tall thing in the way of the subject, and a corner seen across, not a wall face on
    let clear=far;
    for(let t=.3;t<far;t+=.2)if(standing.some(p=>p!==main&&(p.maxY??1)-base>1.1&&gx+vx*t/far>p.minX&&gx+vx*t/far<p.maxX&&gz+vz*t/far>p.minZ&&gz+vz*t/far<p.maxZ)){clear=t;break;}
    const slant=Math.abs(Math.sin(2*heading));
    // how deep the picture is at its two edges: a wall or a door close by fills it with nothing
    const deep=Math.min(...[-1,1].map(s=>{const a=heading+s*across*.44,ux=Math.cos(a),uz=Math.sin(a);
      return Math.min(ux>0?(x+w-gx)/ux:ux<0?(x-gx)/ux:9,uz>0?(z+d-gz)/uz:uz<0?(z-gz)/uz:9);}));
    // and the first piece the lens looks over, near enough to stand in its way
    const close=standing.some(p=>p!==main&&(p.maxY??1)-base>.6&&[-.3,0,.3].some(o=>{const a=heading+o*across;
      return [.5,.8,1.1,1.4].some(t=>{const px=gx+Math.cos(a)*t,pz=gz+Math.sin(a)*t;return px>p.minX&&px<p.maxX&&pz>p.minZ&&pz<p.maxZ;});}));
    const front=main&&Number.isFinite(main.rot)?((gx-aim[0])*Math.sin(main.rot)+(gz-aim[1])*Math.cos(main.rot))/far:0;
    const score=Math.min(far,6)*1.1+seen*.8+slant*1.6+front*1.6+Math.min(deep,2.6)*1.5-(clear<far?3:0)-(close?2.5:0);
    if(!best||score>best.score)best={score,gx,gz,vx:vx/far,vz:vz/far,far};
  }
  if(!best)return null;
  const eye=base+Math.min(EYE,height*.5);
  const at=(k,side)=>new THREE.Vector3(best.gx+best.vx*k-best.vz*side,eye,best.gz+best.vz*k+best.vx*side);
  const target=new THREE.Vector3(aim[0],eye,aim[1]);
  // a step forward and a little to the side, only over floor that is free
  let step=0;const most=Math.min(.7,best.far*.16);
  for(let k=.1;k<=most+1e-9;k+=.1){if(blocked(best.gx+best.vx*k,best.gz+best.vz*k,.25))break;step=k;}
  const inRoom=p=>p.x>x+.25&&p.x<x+w-.25&&p.z>z+.25&&p.z<z+d-.25&&!blocked(p.x,p.z,.2);
  const side=[.45,-.45,.25,-.25,0].find(s=>s===0||inRoom(at(0,s)));
  return {name:'room',room:room.id,kind,lens,from:{position:at(0,side),target,rise:-.07},to:{position:at(step,0),target:target.clone(),rise:-.07}};
}

/* The rooms worth a shot, one of each sort, the ground storey's first; at most `most`. */
export function roomsToShoot(building,most=4){
  const out=[];
  const levels=(building?.levels||[]).filter(l=>Number.isInteger(l?.index)&&l.kind!=='roof'&&l.index>=0).sort((a,b)=>a.index-b.index);
  for(const sorts of ROOMS){
    let pick=null;
    for(const sort of sorts)if(!pick)for(const level of levels){
      for(const room of building.floors?.[level.template]?.rooms||[]){
        const [, ,w,d]=room?.rect||[],role=String(room?.role||'').toLowerCase();
        if(!(w*d>=ROOMY&&Math.min(w,d)>=NARROW)||!sort.test(role)||/bath|toilet|store|corridor/.test(role))continue;
        const size=Math.min(w*d,45)-(level.index>1?6:0);
        if(!pick||size>pick.size)pick={size,level,room};
      }
    }
    if(pick&&!out.some(o=>o.room===pick.room&&o.level===pick.level))out.push(pick);
  }
  return out.slice(0,most).map(({level,room})=>({level,room}));
}

/* The camera at a part (0–1) of a shot: an even move with soft ends. */
export function shotAt(shot,part){
  const k=Math.min(1,Math.max(0,part)),e=k*k*(3-2*k),{from,to}=shot;
  return {position:from.position.clone().lerp(to.position,e),target:from.target.clone().lerp(to.target,e),rise:from.rise+(to.rise-from.rise)*e,lens:shot.lens};
}

/* Every shot of a building, in order: the street, then the rooms, then the building from above. */
export function cinemaShots({building,box,side,ground=0,pieces=[],aspect=1.6,warehouse=false}){
  const outside=outsideShots(box,{side,ground,aspect,eye:warehouse?2.2:1.7}),above=outside.pop(),rooms=[];
  // a store's own picture: down its first rack aisle, from where the page's interior view stands
  if(warehouse)rooms.push({name:'aisle',kind:'hall',lens:lensFor('hall',aspect)});
  for(const {level,room} of roomsToShoot(building,warehouse?3:5)){
    const floor='F'+level.index,base=Number.isFinite(level.elevation)?level.elevation:level.index*(Number(building.floor_height)||3.2);
    const shot=roomShot(room,{base,height:Number(room.height)||Number(level.height)||Number(building.floor_height)||3.2,
      pieces:pieces.filter(p=>p.floor===floor),aspect,kind:warehouse?'hall':'room'});
    if(shot)rooms.push({...shot,floor});
  }
  return [...outside,...rooms,above];
}

/* The tour itself. host: camera, orbit, view(name,floor,room) (the page's own views: what is shown
   and lit), stage() (what cinemaShots takes, with the free part of the screen), frame() (asks for a
   frame) and done() (the visitor took the camera, or the page left the tour). */
export function createCinema(host){
  const {camera,orbit}=host,still=()=>!!globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  let shots=[],at=-1,began=0,phase='off',busy=false,timer=0,veil=null,halt=null,port=null,day=null;
  const on=()=>phase!=='off';
  function shade(dark){
    if(!veil){veil=document.createElement('div');veil.id='guestCinema';veil.setAttribute('aria-hidden','true');
      // On a phone the tools close over the picture: a way out that is seen, not only a touch on the building.
      halt=document.createElement('button');halt.type='button';halt.id='guestCinemaStop';halt.textContent='إيقاف العرض';halt.onclick=stop;
      (document.getElementById('app')||document.body).append(veil,halt);}
    halt.hidden=!on();veil.classList.toggle('on',on());veil.classList.toggle('dark',!!dark);
  }
  function later(seconds,act){clearTimeout(timer);timer=setTimeout(()=>{if(on())act();},seconds*1000);}
  function plan(){
    const stage=host.stage();port=stage.viewport;
    const w=Math.max(port.width*.28,port.width-port.right),h=Math.max(port.height*.4,port.height-port.top-port.bottom);
    port={...port,free:h};
    return cinemaShots({...stage,aspect:w/h});
  }
  function pose(part){
    const v=shotAt(shots[at],part),{width,height,right,top,bottom,free}=port;
    camera.userData.guestBaseFov??=camera.fov;
    camera.fov=deg(2*Math.atan(Math.tan(rad(v.lens/2))*height/free));
    camera.setViewOffset(width,height,right/2,(bottom-top)/2-v.rise*free,width,height);
    camera.position.copy(v.position);orbit.target.copy(v.target);camera.updateProjectionMatrix();
  }
  // a shot that starts where the page's own view stands, and goes on the way it looks
  function walkOn(shot){
    const from=camera.position.clone(),target=orbit.target.clone().setY(from.y),way=target.clone().sub(from).normalize();
    // forward as far as nothing standing in the way comes near; else back, away from it
    let root=camera;while(root.parent)root=root.parent;
    const ray=new THREE.Raycaster(),side=new THREE.Vector3(-way.z,0,way.x);let clear=30;
    for(const [s,y] of [[0,0],[.45,-.3],[-.45,-.3],[.3,-.9],[-.3,-.9]]){
      ray.set(from.clone().addScaledVector(side,s).setY(from.y+y),way);ray.far=clear;ray.camera=camera;
      const hit=ray.intersectObject(root,true).find(h=>h.object.visible&&h.object.isMesh);if(hit)clear=hit.distance;
    }
    const go=clear>6?Math.min(6,clear-5):-1.5;
    shot.from={position:from,target,rise:0};shot.to={position:from.clone().addScaledVector(way,go),target:target.clone().addScaledVector(way,go),rise:0};
  }
  // The low sun of late afternoon, across the front the camera sees; the page's own sun after it.
  function lowSun(side){
    if(day||globalThis.window?.ACS?.guestNight?.())return;
    const v=host.su.sunPosition.value;
    day=[90-deg(Math.acos(THREE.MathUtils.clamp(v.y,-1,1))),deg(Math.atan2(v.x,v.z))];
    const way=new THREE.Vector3(Math.sin(LOW_SUN.turn),0,-Math.cos(LOW_SUN.turn)).applyAxisAngle(new THREE.Vector3(0,1,0),turnOf(side));
    GOLDEN.value=1;host.setSun(LOW_SUN.height,deg(Math.atan2(way.x,way.z)));
  }
  // «ليلاً» holds the sun while it is on: it is put back when the night ends
  function daySun(){if(!day||globalThis.window?.ACS?.guestNight?.())return;const was=day;day=null;GOLDEN.value=0;host.setSun(...was);}
  globalThis.window?.addEventListener?.('acs:guest-night',()=>{if(!on())daySun();});
  function open(index){
    for(let k=0;k<shots.length;k++){
      at=(index+k)%shots.length;const shot=shots[at];
      busy=true;let shown=false;
      try{shown=shot.kind==='outside'||shot.kind==='above'?host.view('exterior'):host.view('interior',shot.floor,shot.room);}finally{busy=false;}
      if(shown!==false&&!shot.from)walkOn(shot);
      if(shown!==false){began=0;phase='move';pose(still()?.6:0);shade(false);host.frame();return true;}
    }
    return false;
  }
  function close(){phase='fade';shade(true);later(TIMES.fade,()=>{if(!open(at+1))stop();});}
  function stop(){if(!on()||busy)return;phase='off';clearTimeout(timer);shade(false);daySun();host.done();}
  orbit.addEventListener('start',stop);
  return {
    start(){stop();shots=[];try{busy=true;host.view('exterior');}finally{busy=false;}shots=plan();phase='move';lowSun(host.stage().side);if(shots.length&&open(0))return true;phase='off';shade(false);daySun();return false;},
    stop,active:on,moving:()=>phase==='move'&&!still(),
    // before every frame while the tour is on
    step(now){
      if(phase!=='move')return;
      began||=now;const part=still()?1:(now-began)/1000/TIMES.move;
      pose(still()?.6:part);
      if(part>=1){phase='hold';later(TIMES.hold,close);}
    },
    refit(){if(on()){const next=at;shots=plan();at=Math.min(next,shots.length-1);pose(phase==='move'?0:1);}},
    // one shot of the tour, at rest at a part of its move (pictures of it, and its tests)
    show(index,part=.7){if(!shots.length||!open(index))return false;clearTimeout(timer);phase='hold';pose(part);host.frame();return true;},
    inspect:()=>({phase,at,shots:shots.map(s=>({name:s.name,room:s.room||null,floor:s.floor||null,lens:s.lens}))}),
  };
}

/* «جولة تلقائية»: one turn round the building in `seconds`, the visitor still free to tilt or come
   closer. OrbitControls turns by a step a frame: the step follows the time between frames, so a
   slow device turns at the same pace. */
export function steadyTurn(orbit,here,seconds=45){
  let last=null;
  orbit.addEventListener('change',()=>{
    if(!orbit.autoRotate||!here())return;
    const now=performance.now(),dt=last===null?1/60:Math.min(.25,(now-last)/1000);last=now;
    orbit.autoRotateSpeed=dt*60*60/seconds;
  });
  return ()=>{last=null;orbit.autoRotateSpeed=60/seconds;orbit.autoRotate=true;};
}
