/* The composed shots of the cinematic tour (owner, 2026-12-23: the 3D seen as a film is shot).

   Each shot is a camera with a longer lens than the free view, placed where a photographer would
   stand, and one slow move. Planned from the building, the furniture shown and the box of what is
   drawn; nothing here draws, and nothing in the model, the plan or a file changes. */
import * as THREE from 'three';
import {frameRoom} from './room-framing.mjs';

const rad=THREE.MathUtils.degToRad,deg=THREE.MathUtils.radToDeg;
export const LENS={outside:30,above:34,room:44,hall:40};   // upright angle of view, degrees, on a wide picture
const WIDEST=74;                                  // an upright phone's lens inside a room, at most
const SIDE_MIN=46;                                // and what a room's shot shows across, at least
export const TIMES={move:6.5,hold:3,fade:.45};    // seconds
const LOW_SUN={height:20,turn:-.62};                // degrees up, and radians round from the front
// How far the light is that of late afternoon (0 day, 1 low sun): read by the sky and ground
// (render/outdoors.mjs) and by the light (render/studio-light.mjs). Set only while the tour is on.
export const GOLDEN={value:0};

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

/* Where a camera that looks down stands to fill the picture with the box: how far along `way`, and
   the point it looks at, so that what is seen of the box is in the middle. */
function fillFrame(box,way,lens,aspect,room=1.04){
  const high=Math.tan(rad(lens/2)),wide=high*aspect,back=way.clone().normalize(),right=new THREE.Vector3(back.z,0,-back.x).normalize(),up=new THREE.Vector3().crossVectors(back,right);
  const target=box.getCenter(new THREE.Vector3()),corners=cornersOf(box);let far=0;
  for(let turn=0;turn<6;turn++){
    let a=.5,b=2000;const seen=d=>{let l=9e9,r=-9e9,t=-9e9,u=9e9,near=9e9;
      for(const c of corners){const v=c.clone().sub(target),z=d-v.dot(back);near=Math.min(near,z);if(z<.5)continue;const p=v.dot(right)/z,q=v.dot(up)/z;l=Math.min(l,p);r=Math.max(r,p);u=Math.min(u,q);t=Math.max(t,q);}
      return {l,r,t,u,fits:near>.5&&(r-l)*room<=2*wide&&(t-u)*room<=2*high};};
    for(let k=0;k<40;k++){const m=(a+b)/2;if(seen(m).fits)b=m;else a=m;}
    far=b;const s=seen(b);target.addScaledVector(right,(s.l+s.r)/2*b).addScaledVector(up,(s.u+s.t)/2*b);
  }
  return {position:target.clone().addScaledVector(back,far),target,rise:0};
}

/* The building from its street, across one corner and low, and once from above, coming down. */
export function outsideShots(box,{side='N',ground=0,aspect=1.6,eye=1.7}={}){
  const up=new THREE.Vector3(0,1,0),lens=lensFor('outside',aspect);
  // A single storey stands behind its own wall: it is seen from over the wall, as from a crane.
  // On an upright phone from higher still, so its courtyard and roofs fill the tall picture.
  const upright=aspect<1,height=box.max.y-ground,low=height<6,stand=low?height*(upright?3.4:2.1):eye;
  // An upright phone comes closer: the front fills the picture and runs out of it at the sides.
  // A low building stands in the lower part of the picture, its foot a quarter of the way up: the
  // rest is sky, not bare ground.
  const street=(turn,near)=>{
    const f=levelFrame(box,new THREE.Vector3(Math.sin(turn),0,-Math.cos(turn)).applyAxisAngle(up,turnOf(side)),ground+stand,lens,aspect,near*(upright?low?.5:.6:low?.66:.86));
    f.rise=Math.max(f.rise,f.foot+.25);return f;
  };
  const above=(turn,rise,near)=>fillFrame(box,new THREE.Vector3(Math.sin(turn),rise,-Math.cos(turn)).applyAxisAngle(up,turnOf(side)),LENS.above,aspect,near);
  // A long building (a warehouse and its docks) would stand far off as a thin strip: it is seen along
  // its front from over the yard's wall, dock after dock, and whole from above.
  const alongX=side==='N'||side==='S'||!'EW'.includes(side),long=alongX?box.max.x-box.min.x:box.max.z-box.min.z,yard=[];
  if(long>45){
    const turn=turnOf(side),reach=upright?52:40,middle=box.getCenter(new THREE.Vector3()),deep=(alongX?box.max.z-box.min.z:box.max.x-box.min.x)/2;
    // along: from the middle of the front towards its end; out: before the front
    const spot=(along,out,y)=>new THREE.Vector3(along,0,-deep-out).applyAxisAngle(up,turn).add(middle).setY(y),high=ground+6.5;
    const pose=(along,out,rise)=>({position:spot(along,out,high),target:spot(along-26,out-15,high),rise});
    yard.push({name:'yard',kind:'outside',lens:reach,from:pose(long/2+1,17,-.14),to:pose(long/2-7,13,-.14)});
  }
  return [
    ...(yard.length?yard:[{name:'street',kind:'outside',lens,from:street(.8,1.12),to:street(.46,1.02)}]),
    {name:'above',kind:'above',lens:LENS.above,...(upright?{from:above(-.55,1.3,1.1),to:above(-.25,1,1.02)}:{from:above(-.8,.8,1.12),to:above(-.5,.6,1.02)})},
  ];
}

const ROOMS=[[/majlis|sitting|lounge/],[/living/],[/dining/],[/master/,/bedroom/],[/kitchen/],[/office|meeting|reception|lobby/]];
const ROOMY=12,NARROW=2.9;   // m² and m: less than this has no place to stand back in

/* One room as it is photographed (render/room-framing.mjs): the picture it ends on is the best of
   the room, and it is reached by a slow step in or aside, over free floor. */
export function roomShot(room,{base=0,height=3,pieces=[],aspect=1.6,kind='room'}={}){
  const [x,z,w,d]=room.rect||[];
  if(![x,z,w,d].every(Number.isFinite)||w<2.4||d<2.4)return null;
  // a small room asks for a wider lens, within what still draws it true
  const lens=Math.max(lensFor(kind,aspect),Math.min(56,50+Math.max(0,5-Math.hypot(w,d)*.72)*4));
  const best=frameRoom(room,{base,height,pieces,aspect,lens});if(!best)return null;
  const ux=Math.cos(best.heading),uz=Math.sin(best.heading),far=2.4;
  const at=v=>new THREE.Vector3(v.x,v.eye,v.z),toward=v=>new THREE.Vector3(v.x+Math.cos(v.heading)*far,v.eye,v.z+Math.sin(v.heading)*far);
  // where it starts: the best picture a short way back or aside, with nothing on the way
  let from=null;
  for(const back of[0,.2,.4,.6])for(const side of[-.6,-.4,-.25,0,.25,.4,.6])for(const turn of[-.1,0,.1]){
    const way=Math.hypot(back,side);if(way<.25||way>.75)continue;
    const v={...best,x:best.x-ux*back-uz*side,z:best.z-uz*back+ux*side,heading:best.heading+turn};
    if(![0,.25,.5,.75,1].every(k=>best.free(best.x+(v.x-best.x)*k,best.z+(v.z-best.z)*k,.22)))continue;
    const score=best.rate(v)+way*1.5;if(!from||score>from.score)from={...v,score};   // a move that is seen as one
  }
  from||=best;
  return {name:'room',room:room.id,kind,lens:best.lens,from:{position:at(from),target:toward(from),rise:best.rise},to:{position:at(best),target:toward(best),rise:best.rise}};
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
    // the screen turned: the shots are measured again, and the open one goes on in the room the page
    // shows. One that started from the page's own view keeps its places, for they are not planned.
    refit(){
      if(!on())return;const was=shots[at];shots=plan();
      const here=shots.findIndex(s=>s.name===was.name&&s.room===was.room&&s.floor===was.floor);
      if(here<0)shots.splice(at=Math.min(at,shots.length),0,was);else at=here;
      shots[at].from||=was.from;shots[at].to||=was.to;pose(phase==='move'?0:1);
    },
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
