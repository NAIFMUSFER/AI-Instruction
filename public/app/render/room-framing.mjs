/* Where a room is photographed from (owner, 2026-12-24: the camera's place was badly chosen).

   Every free spot of the floor is tried, looking several ways, and each picture is judged as a
   photographer would judge it: the room's main piece whole in it and not hidden, the others round
   it, the floor they stand on, a window if there is one, and nothing close before the lens: no
   lamp in the middle, no chair's back, no wall. Boxes only: nothing here draws, and nothing in the
   model, the plan or a file changes. */
const rad=v=>v*Math.PI/180;

// What each kind of piece is worth in the picture of its room. The largest of the first group that
// stands in it is what the room is photographed for.
const MAIN=[/^bed$|^bed_|_bed$/,/^sofa|^majlis/,/^dining|^table|^meeting/,/^island/,/^kitchen|^counter|^cabinet/,/^desk|^reception/];
const WORTH=[[/^majlis|^sofa/,1.6],[/^kitchen|^island|^counter|^cabinet|^fridge|^oven|^sink/,1.3],[/^coffee|^tvunit|^armchair/,.9],[/^wardrobe|^desk|^dresser|^nightstand/,.8],[/^chair/,.2],[/^plant/,.3]];
const FITTED=/^kitchen|^island|^counter|^cabinet|^fridge|^oven|^sink|^dining|^table|^meeting|^coffee|^plant|^wardrobe/;   // no back to be seen from, or against a wall
const RUN=/^kitchen|^counter|^cabinet|^sink|^oven|^stove|^dishwasher/;
const HEADBOARD=1.15;   // metres: a bed's box is as high as its mattress
const worth=kind=>(WORTH.find(([w])=>w.test(kind))||[0,.5])[1];

/* The first thing a line meets: how far, 0 to 1 of the way (1 when nothing stands in it). */
function meets(b,ox,oy,oz,dx,dy,dz,most){
  let near=1e-4,far=most;
  for(const[o,d,lo,hi]of[[ox,dx,b.minX,b.maxX],[oy,dy,b.minY,b.maxY],[oz,dz,b.minZ,b.maxZ]]){
    if(Math.abs(d)<1e-9){if(o<lo||o>hi)return most;continue;}
    let a=(lo-o)/d,c=(hi-o)/d;if(a>c)[a,c]=[c,a];
    if(a>near)near=a;if(c<far)far=c;if(near>far)return most;
  }
  return near;
}
// Points over a box that tell whether it is seen: its top and its four sides.
function pointsOf(b){
  const out=[],at=(u,v,t)=>out.push([b.minX+(b.maxX-b.minX)*u,b.minY+(b.maxY-b.minY)*v,b.minZ+(b.maxZ-b.minZ)*t]);
  for(const u of[.04,.5,.96])for(const t of[.04,.5,.96])at(u,1.002,t);
  for(const s of[-.002,1.002])for(const u of[.04,.5,.96]){at(s,.25,u);at(u,.25,s);}
  return out;
}

/* room: {rect,windows,doors}; pieces: the boxes that stand in it ({kind,rot,minX…maxZ}), those with
   `hang` hung from its ceiling. Gives the spot ({x,z,eye}), the way it looks (heading, radians), the
   lens and how far the picture is raised, or null where there is no floor to stand on. */
export function frameRoom(room,{base=0,height=3,pieces=[],aspect=1.6,lens=50}={}){
  const[x,z,w,d]=room.rect,top=base+height;
  const inside=pieces.filter(p=>{const cx=(p.minX+p.maxX)/2,cz=(p.minZ+p.maxZ)/2;return cx>x&&cx<x+w&&cz>z&&cz<z+d&&p.maxY-p.minY>.25;});
  const standing=inside.filter(p=>!p.hang&&p.minY-base<1.6),area=p=>(p.maxX-p.minX)*(p.maxZ-p.minZ);
  const kind=p=>String(p.kind||'').toLowerCase();
  let main=null;for(const sort of MAIN){main=standing.filter(p=>sort.test(kind(p))).sort((a,b)=>area(b)-area(a))[0];if(main)break;}
  main||=[...standing].sort((a,b)=>area(b)-area(a))[0]||null;
  // a kitchen is seen for its whole run: the units that stand in one line with the longest
  if(main&&RUN.test(kind(main))){
    const run={...main},parts=new Set([main]);
    for(let more=true;more;){
      more=false;for(const p of standing){
        if(parts.has(p)||!RUN.test(kind(p))||p.maxY-p.minY>1.3||p.minX>run.maxX+.12||p.maxX<run.minX-.12||p.minZ>run.maxZ+.12||p.maxZ<run.minZ-.12)continue;
        const one={...run,minX:Math.min(run.minX,p.minX),maxX:Math.max(run.maxX,p.maxX),minZ:Math.min(run.minZ,p.minZ),maxZ:Math.max(run.maxZ,p.maxZ),maxY:Math.max(run.maxY,p.maxY)};
        if(area(one)>[...parts,p].reduce((n,q)=>n+area(q),0)*1.35)continue;
        Object.assign(run,one);parts.add(p);more=true;
      }
    }
    if(parts.size>1){for(const p of parts)for(const list of[inside,standing]){const at=list.indexOf(p);if(at>=0)list.splice(at,1);}main=run;inside.push(run);standing.push(run);}
  }
  const middle=p=>[(p.minX+p.maxX)/2,(p.minZ+p.maxZ)/2],aim=main?middle(main):[x+w/2,z+d/2];
  // what stands far from the main piece is not worth stepping back for
  const beside=p=>Math.hypot(Math.max(0,p.minX-main.maxX,main.minX-p.maxX),Math.max(0,p.minZ-main.maxZ,main.minZ-p.maxZ))<1.6?1:.3;
  const things=standing.map(p=>({p,points:pointsOf(p),worth:p===main?3:worth(kind(p))*beside(p)})),all=things.reduce((n,t)=>n+t.worth,0)||1;
  // The side a piece is seen from: the way a seat or a bed is turned; away from its wall for what is fitted.
  const turned=p=>Number.isFinite(p.rot)&&!FITTED.test(kind(p))?[Math.sin(p.rot),Math.cos(p.rot)]:null;
  const out=main&&!turned(main)?[[0,-1,z+d-main.maxZ],[0,1,main.minZ-z],[-1,0,x+w-main.maxX],[1,0,main.minX-x]].sort((a,b)=>a[2]-b[2]):[],front=main&&turned(main)||(out.length&&out[0][2]<.7&&out[1][2]-out[0][2]>.2?out[0]:null);
  for(const p of standing){
    const way=/bed/.test(kind(p))&&p.maxY-p.minY<1&&turned(p);if(!way)continue;
    const[cx,cz]=middle(p),hx=(p.maxX-p.minX)/2,hz=(p.maxZ-p.minZ)/2,b=Math.abs(way[0])>Math.abs(way[1])?[cx-Math.sign(way[0])*hx,cz,.06,hz]:[cx,cz-Math.sign(way[1])*hz,hx,.06];
    inside.push({kind:'headboard',rot:p.rot,minX:b[0]-b[2],maxX:b[0]+b[2],minZ:b[1]-b[3],maxZ:b[1]+b[3],minY:p.minY,maxY:p.minY+HEADBOARD});
  }
  const fronts=new Map(inside.map(p=>[p,!p.hang&&turned(p)]));
  const free=(px,pz,gap)=>px>x+gap&&px<x+w-gap&&pz>z+gap&&pz<z+d-gap&&!standing.some(p=>px>p.minX-gap&&px<p.maxX+gap&&pz>p.minZ-gap&&pz<p.maxZ+gap);
  const openings=[...(room.windows||[]).map(o=>[o,true]),...(room.doors||[]).map(o=>[o,false])];

  /* One picture: what of each piece is whole in it, then what fills the rest of it. */
  function judge(v,close){
    const ux=Math.cos(v.heading),uz=Math.sin(v.heading),high=Math.tan(rad(v.lens/2)),wide=high*aspect;
    let whole=0,lead=0;
    for(const t of things){
      const seen=close.get(t);let n=0;
      for(let i=0;i<t.points.length;i++){
        if(!seen[i])continue;const[px,py,pz]=t.points[i],rx=px-v.x,rz=pz-v.z,far=rx*ux+rz*uz;
        if(far<.2)continue;const a=(rz*ux-rx*uz)/far/wide,b=(py-v.eye)/far/high-2*v.rise;
        if(Math.abs(a)<.95&&Math.abs(b)<.95)n++;
      }
      // of what can be seen of it, how much the picture holds; less than two fifths seen is a hidden piece
      const part=n/Math.max(seen.filter(Boolean).length,t.points.length*.4);if(t.p===main)lead=part;whole+=t.worth*part*part;
    }
    const slant=Math.abs(Math.sin(2*v.heading)),face=front?-(front[0]*ux+front[1]*uz):0;
    // a large room is seen from beside its furniture, not across a bare floor
    const far=Math.max(0,Math.hypot(aim[0]-v.x,aim[1]-v.z)-3.6);
    return {score:whole/all*5+lead**3*4+slant*.7+face*1.1-far*.9,ux,uz,high,wide};
  }
  const COLS=aspect<1?8:13,ROWS=aspect<1?14:9;
  function fill(v,j){
    const n=COLS*ROWS;let near=0,lamp=0,back=0,floor=0,glass=0,wall=0,door=0,share=0,deep=0;const sizes=new Map();
    for(let r=0;r<ROWS;r++)for(let c=0;c<COLS;c++){
      const a=((c+.5)/COLS*2-1),b=((r+.5)/ROWS*2-1),dx=j.ux-j.uz*a*j.wide,dz=j.uz+j.ux*a*j.wide,dy=(b+2*v.rise)*j.high;
      // the room's own faces, one step of the way being one metre before the lens
      const tx=dx>0?(x+w-v.x)/dx:dx<0?(x-v.x)/dx:99,tz=dz>0?(z+d-v.z)/dz:dz<0?(z-v.z)/dz:99,ty=dy>0?(top-v.eye)/dy:dy<0?(base-v.eye)/dy:99;
      const end=Math.min(tx,tz,ty);let first=end,hit=null;
      for(const p of inside){const t=meets(p,v.x,v.eye,v.z,dx,dy,dz,first);if(t<first){first=t;hit=p;}}
      const reach=first*Math.hypot(dx,dy,dz);deep+=Math.min(reach,6);
      if(hit){if(hit.hang)lamp+=Math.abs(a)<.6&&Math.abs(b)<.6?1:.5;const way=fronts.get(hit);if(way&&(v.x-(hit.minX+hit.maxX)/2)*way[0]+(v.z-(hit.minZ+hit.maxZ)/2)*way[1]<0)back++;if(hit===main)share++;else if(!hit.hang)sizes.set(hit,(sizes.get(hit)||0)+1);if(reach<(hit===main?1.1:1.5))near++;continue;}
      if(end===ty){if(dy<0)floor++;continue;}
      const px=v.x+dx*end,py=v.eye+dy*end-base,pz=v.z+dz*end,edge=end===tx?(dx>0?'E':'W'):dz>0?'S':'N',along=end===tx?pz-z:px-x;
      const open=openings.find(([o])=>o.edge===edge&&Math.abs(along-o.offset)<(o.width||1)/2&&py>(o.sill||0)&&py<(o.sill||0)+(o.height||2.1));
      if(open?.[1])glass++;else{if(open)door++;wall++;if(reach<1.3)near++;}
    }
    const over=(v,most)=>Math.max(0,v/n-most);
    // the piece a room is seen for takes a tenth to a third of the picture; the floor it stands on shows
    return j.score+Math.min(share/n,.14)*13-over(share,.36)*5-over(near,.03)*15-over(back,.05)*4-over(Math.max(0,...sizes.values()),.09)*14-over(door,.06)*10-over(lamp,.05)*14-over(wall,.32)*8
      +Math.min(floor/n,.16)*6-over(floor,.36)*6+Math.min(glass/n,.14)*11-over(glass,.35)*2+Math.min(deep/n,3.4)*.45;
  }

  const spots=[],step=Math.max(.3,Math.sqrt(w*d)/14);
  for(let gx=x+.35;gx<=x+w-.35+1e-9;gx+=step)for(let gz=z+.35;gz<=z+d-.35+1e-9;gz+=step)if(free(gx,gz,.3)&&Math.hypot(aim[0]-gx,aim[1]-gz)>1.2)spots.push([gx,gz]);
  const close=(px,py,pz)=>new Map(things.map(t=>[t,t.points.map(([a,b,c])=>!inside.some(p=>meets(p,px,py,pz,a-px,b-py,c-pz,1)<(p===t.p?.985:.995)))]));
  const eyes=[1.35,1.55].map(e=>base+Math.min(e,height*.5)),rises=[-.06,-.12,-.18],lenses=[lens,lens*.86];
  let list=[];
  for(const[sx,sz]of spots)for(const eye of eyes){
    const seen=close(sx,eye,sz),to=Math.atan2(aim[1]-sz,aim[0]-sx);
    for(const turn of[-.36,-.24,-.12,0,.12,.24,.36])for(const long of lenses)for(const rise of rises){
      const v={x:sx,z:sz,eye,heading:to+turn,lens:long,rise},j=judge(v,seen);list.push({v,j});
    }
  }
  if(!list.length)return null;
  list.sort((a,b)=>b.j.score-a.j.score);
  const rate=(v,seen)=>fill(v,judge(v,seen||close(v.x,v.eye,v.z)));
  let best=null;const tried=new Map();
  for(const{v,j}of list){   // the best few of each spot, a spot at a time
    const key=v.x.toFixed(2)+v.z.toFixed(2),n=tried.get(key)||0;if(n>=6)continue;if(!n&&tried.size>=60)break;tried.set(key,n+1);
    const score=fill(v,j);if(!best||score>best.score)best={...v,score};
  }
  return {...best,aim,main,free,rate};
}

/* The same for a room the visitor opens by its name and then turns in: where the eye stands and what
   it looks at, a little downward instead of the raised picture. lens is what the free part of the
   screen shows from top to bottom. Null where nothing stands in the room to look at. */
export function roomPlace(room,{base=0,height=3,pieces=[],aspect=1.6,lens=50}={}){
  const[,,w,d]=room?.rect||[];if(!(w>=2.4&&d>=2.4))return null;
  const best=frameRoom(room,{base,height,pieces,aspect,lens});if(!best?.main)return null;
  const ux=Math.cos(best.heading),uz=Math.sin(best.heading),far=Math.min(4,Math.max(1.6,(best.aim[0]-best.x)*ux+(best.aim[1]-best.z)*uz));
  return {position:[best.x,best.eye,best.z],target:[best.x+ux*far,best.eye+far*2*best.rise*Math.tan(rad(best.lens/2)),best.z+uz*far]};
}

/* A furnished room is entered where it is best seen. focus: the place guestFocus gave the view
   ({source:'F0|<room>',position,target}), changed here; a porch, a rack aisle and an empty room keep it. */
export function enterRoom(focus,building,{pieces=[],blocked=()=>false,aspect,lens}={}){
  const [floor,id]=String(focus.source).split('|'),level=building?.levels?.find(l=>'F'+l?.index===floor);
  const room=building?.floors?.[level?.template]?.rooms?.find(r=>r?.id===id&&Array.isArray(r.rect));if(focus.approach||!room)return focus;
  const height=Number(level.height)||Number(building.floor_height)||3.2,base=Number.isFinite(level.elevation)?level.elevation:level.index*height;
  const place=roomPlace(room,{base,height:Number(room.height)||height,pieces:pieces.filter(p=>p.floor===floor),aspect,lens});
  if(!place||blocked(place.position[0],place.position[2],floor))return focus;
  focus.position.fromArray(place.position);focus.target.fromArray(place.target);
  // how far the view runs before a wall or a piece
  const [x,z,w,d]=room.rect,[px,,pz]=place.position,far=Math.hypot(place.target[0]-px,place.target[2]-pz),ux=(place.target[0]-px)/far,uz=(place.target[2]-pz)/far;let seen=0;
  for(;seen<30;seen+=.1){const ax=px+ux*seen,az=pz+uz*seen;if(ax<x||ax>x+w||az<z||az>z+d||blocked(ax,az,floor))break;}
  focus.seen=Math.round(seen*100)/100;return focus;
}
