/* The drawn parts of a stair, in the visitor's studio, the member's studio and the account's own
   viewer: which mesh is one, and which of them are seen with the storey they come up to. */
// What a walker climbs or keeps off as a stair: a tread, landing or rail of a stair object (acs_stair),
// of a stair room's stair (acs_stair_room), of an object with a stair in its name, or a component of a
// stair whatever its id («st_reply|f1_t01»: its treads stopped the walker as a wall).
export function walkedStair(name,extras){
  const parts=String(name||'').split('|');
  if(parts[0]!=='OBJ')return false;
  return Boolean(extras?.acs_stair||extras?.acs_stair_room)||/stair|درج|سلم/i.test(parts.slice(3).join('|'))||COMPONENT.test(parts[4]);
}
// A part of the stair itself, as the approved file and the studio name it: a stair room's, a component of
// a stair object whatever its id («core_a|f1_t01»), or an object whose own word is a stair («السلم الرئيسي»,
// «stairs1000»). A cupboard under the stair, its handrail, a column beside it and a chest with a drawer
// («خزانة بثلاثة أدراج ودرج») only name one.
const COMPONENT=/^(?:f[12]_t\d+|mid_landing)$/;
const OWN_WORD=/^(?:ال)?(?:درج(?:ات|ة)?|سلم|سلالم)(?![ء-ي])|(?:^|[^a-z])stair(?:s|case|way)?(?:[\s_-]*(?:flight|landing|step|tread|riser|run)s?)?[\s_-]*\d*$/i;
export function stairPart(name,extras){
  const [kind,,,own='',part='']=String(name||'').split('|');
  if(kind!=='OBJ'&&kind!=='FURN')return false;
  return Boolean(extras?.acs_stair||extras?.acs_stair_room)||own==='stair_room'||COMPONENT.test(part)||OWN_WORD.test(own);
}
// The stone the studio gives a stair whose design names no colour: plain concrete on a white floor was
// hardly seen, least of all from above. core/viewer.js holds the same value for the models it draws.
export const STAIR_STONE='#7a6f62';
// The stair is drawn in the storey it starts from, so the storey it comes up to, shown alone, had a
// bare hole in its stair room; on the top storey, which starts none, the stair looked missing (the
// owner, 28 Dec 2026: «والدرج غير موجود في المجسم»). Its last steps are shown with that storey too, as
// a floor plan shows the stair going down: no more of them than this far under the floor, so no
// flight hangs under a storey shown alone.
export const ARRIVING_M=1.3;
const REACHES_M=.45;   // a last step stands at most this far under the floor it reaches
// The parts of each stair, by the storey and the room it stands in.
function stairsOf(parts){
  const stairs=new Map();
  for(const part of parts){const key=part.level+'|'+part.room;stairs.has(key)?stairs.get(key).push(part):stairs.set(key,[part]);}
  return stairs;
}
// parts: [{item, level, room, top}], the drawn parts of stairs (metres in the model); storeys:
// [[index, the height of its floor]]. Returns Map(item -> the index of the storey it comes up to).
export function arrivingParts(parts,storeys){
  const out=new Map();
  for(const steps of stairsOf(parts).values()){
    const high=Math.max(...steps.map(s=>s.top));
    const to=storeys.filter(([index,y])=>index>steps[0].level&&y>=high-.1&&y-high<=REACHES_M).sort((a,b)=>a[1]-b[1])[0];
    if(to)for(const s of steps)if(s.top>=to[1]-ARRIVING_M)out.set(s.item,to[0]);
  }
  return out;
}
// Where a walker stands before a stair, looking along it: at its foot, a step before the first tread, or
// (down) at its head, a step past the last one. steps: the boxes ({min, max}) of one stair's parts; clear(x,
// z): a person can stand there, on the storey's floor; way(x, z): one can pass there, so no wall and no gap
// lies between that place and the step; open(x, z), at the head: no floor covers the next step down.
// The middle of the step first, then to its sides where a wall or a gap lies before its middle.
// {x, z, yaw} (forward is (-sin, -cos)), or null: no two treads, no way to them, or covered.
export function stairStand(steps,clear,down=false,way=clear,open=()=>true){
  const treads=steps.filter(b=>Math.min(b.max.x-b.min.x,b.max.z-b.min.z)>=.15).sort((a,b)=>a.max.y-b.max.y);
  if(down)treads.reverse();
  const first=treads[0],next=treads.find(b=>Math.abs(b.max.y-first.max.y)>.02);if(!next)return null;
  const mid=b=>[(b.min.x+b.max.x)/2,(b.min.z+b.max.z)/2],[x,z]=mid(first),[u,v]=mid(next),alongX=Math.abs(u-x)>Math.abs(v-z);
  if(down&&!open(u,v))return null;
  const dx=alongX?Math.sign(u-x):0,dz=alongX?0:Math.sign(v-z),half=(alongX?first.max.x-first.min.x:first.max.z-first.min.z)/2;
  const wide=(alongX?first.max.z-first.min.z:first.max.x-first.min.x)/2,beside=[0];
  for(let k=.15;k<wide-.04;k+=.15)beside.push(k,-k);
  for(const to of beside)for(const back of [.9,.75,.6,.5,.4,.32]){
    const at=k=>[x-dx*(half+k)+dz*to,z-dz*(half+k)+dx*to],[ax,az]=at(back);let free=clear(ax,az);
    for(let k=back;free&&k>.01;k-=.03)free=way(...at(k));
    if(free)return {x:ax,z:az,yaw:Math.atan2(-dx,-dz)};
  }
  return null;
}
// A stair up from a basement comes through the ground the page lays under the building, which covered it:
// nobody on the ground floor saw it, and nobody could walk down it (29 Dec 2026). The file's own plot is
// open there (acs_compiler.ground_openings). parts: [{level, room, box}], the drawn parts of stairs; y: the
// height of that ground. The rectangles to leave open, [x0, z0, x1, z1].
export function groundOpenings(parts,y){
  return [...stairsOf(parts).values()].map(s=>s.map(p=>p.box)).filter(s=>Math.min(...s.map(b=>b.min.y))<y-1&&Math.max(...s.map(b=>b.max.y))>y-.35)
    .map(s=>[Math.min(...s.map(b=>b.min.x)),Math.min(...s.map(b=>b.min.z)),Math.max(...s.map(b=>b.max.x)),Math.max(...s.map(b=>b.max.z))]);
}
const cut=(poly,k,at,sign)=>{const out=[];
  poly.forEach((p,i)=>{const q=poly[(i+1)%poly.length],a=sign*(p[k]-at),b=sign*(q[k]-at);if(a>=0)out.push(p);
    if(a*b<0){const t=a/(a-b);out.push(p.map((v,j)=>v+(q[j]-v)*t));}});
  return out;};
// The same ground, a flat indexed geometry in x and y laid down at (x, z), open over those rectangles:
// each triangle under one is cut round it, its texture and colours kept. What was cut away stays behind
// the rest and is not drawn: closeGround draws it again.
export function openGround(geometry,rects,x=0,z=0){
  if(!rects.length)return geometry;
  const from=[...geometry.index.array],names=Object.keys(geometry.attributes),index=[],away=[],place=names.indexOf('position');
  const sizes=names.map(n=>geometry.attributes[n].itemSize),at=sizes.map((v,i)=>sizes.slice(0,i).reduce((a,b)=>a+b,0)),X=at[place],Y=X+1;
  const values=names.map(n=>[...geometry.attributes[n].array]);let count=geometry.attributes.position.count;
  const corner=i=>names.flatMap((n,k)=>values[k].slice(i*sizes[k],(i+1)*sizes[k]));
  const add=p=>{names.forEach((n,k)=>values[k].push(...p.slice(at[k],at[k]+sizes[k])));return count++;};
  const fan=(piece,to)=>{const n=piece.map(add);for(let k=2;k<n.length;k++)to.push(n[0],n[k-1],n[k]);};
  const holes=rects.map(r=>[r[0]-x,z-r[3],r[2]-x,z-r[1]]);
  for(let i=0;i<from.length;i+=3){
    const ids=from.slice(i,i+3),P=ids.map(k=>[values[place][k*3],values[place][k*3+1]]);
    const low=k=>Math.min(...P.map(p=>p[k])),high=k=>Math.max(...P.map(p=>p[k])),over=holes.filter(h=>low(0)<h[2]&&high(0)>h[0]&&low(1)<h[3]&&high(1)>h[1]);
    if(!over.length){index.push(...ids);continue;}
    let pieces=[ids.map(corner)];
    for(const h of over)pieces=pieces.flatMap(piece=>{const kept=[];let rest=piece;
      for(const [k,v,side] of [[X,h[0],-1],[X,h[2],1],[Y,h[1],-1],[Y,h[3],1]]){if(rest.length<3)break;const out=cut(rest,k,v,side);if(out.length>2)kept.push(out);rest=cut(rest,k,v,-side);}
      if(rest.length>2)fan(rest,away);return kept;});
    for(const piece of pieces)fan(piece,index);
  }
  names.forEach((n,k)=>{const a=geometry.attributes[n];geometry.setAttribute(n,new a.constructor(new a.array.constructor(values[k]),sizes[k],a.normalized));});
  geometry.setIndex(index.concat(away));geometry.setDrawRange(0,index.length);geometry.userData.open=index.length;return geometry;
}
export function closeGround(geometry,closed){const open=geometry.userData.open;if(open!==undefined)geometry.setDrawRange(0,closed?Infinity:open);}
// The piece of the file's plot that is open there, [x0, z0, x1, z1]: the top of the plot's own mesh `plane`
// carried on over it, so it has its height, pattern and material, a changed one too.
function plotLid(THREE,plane,[x0,z0,x1,z1]){
  const from=plane.geometry,names=Object.keys(from.attributes),index=from.index?.array||from.attributes.position.array.map((_,i)=>i).subarray(0,from.attributes.position.count);
  const value=(n,i)=>Array.from({length:from.attributes[n].itemSize},(_,k)=>from.attributes[n].getComponent(i,k));
  let top=null,size=0;
  for(let i=0;i+2<index.length;i+=3){const ids=[index[i],index[i+1],index[i+2]],[a,b,c]=ids.map(k=>value('position',k)),up=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]);if(up>size){size=up;top={ids,a,b,c};}}
  if(!top)return null;
  const {ids,a,b,c}=top,weights=(x,z)=>{const v=((x-a[0])*(c[2]-a[2])-(z-a[2])*(c[0]-a[0]))/-size,w=((z-a[2])*(b[0]-a[0])-(x-a[0])*(b[2]-a[2]))/-size;return [1-v-w,v,w];};
  const corners=[[x0,z0],[x0,z1],[x1,z1],[x1,z0]].map(p=>weights(...p)),geometry=new THREE.BufferGeometry();
  for(const n of names){const at=ids.map(k=>value(n,k));geometry.setAttribute(n,new THREE.Float32BufferAttribute(corners.flatMap(w=>at[0].map((_,k)=>w[0]*at[0][k]+w[1]*at[1][k]+w[2]*at[2][k])),at[0].length));}
  geometry.setIndex([0,1,2,0,2,3]);
  const lid=new THREE.Mesh(geometry,plane.material);lid.receiveShadow=true;
  Object.defineProperty(lid,'material',{get:()=>plane.material,set(){},enumerable:true});
  return lid;
}
// The openings a basement's stairs come up through, in the page's ground and in the file's plot (plane: a
// mesh of it, or none). With every storey shown they stand open. A storey shown alone hides the basement, and
// left a hole to the sky beside it (29 Dec 2026): over the ground the plot is closed again, and the ground
// storey keeps the opening with the stair's last steps in it, over a floor just under them. A page's ground
// that lies under the basement itself has no stair through it and stays whole. storeys: [[index, the height
// of its floor]], as arrivingParts has them; the ground storey is the lowest one not under the plot,
// whatever its number (a file may count its basement as 0).
export function stairwells(THREE,{scene,ground,rects,plane=null,storeys=[]}){
  if(plane&&rects.length)plane.geometry.computeBoundingBox();
  const level=ground.userData.level??ground.position.y,y=plane&&rects.length?plane.geometry.boundingBox.max.y:level;
  const group=new THREE.Group(),lids=[],pits=[],deep=ARRIVING_M+.1,open=level>y-deep?rects:[];group.name='STAIRWELLS';group.userData.presentationOnly=true;
  openGround(ground.geometry,open,ground.position.x,ground.position.z);ground.userData.open=open;
  const above=rects.length?storeys.filter(row=>row[1]>y-.35).map(row=>row[0]):[],street=above.length?Math.min(...above):0;
  for(const r of rects){
    const lid=plane&&plotLid(THREE,plane,r);if(lid)lids.push(lid);
    const pit=new THREE.Mesh(new THREE.BoxGeometry(r[2]-r[0],deep,r[3]-r[1]),new THREE.MeshStandardMaterial({color:0x9a948a,roughness:1,side:THREE.BackSide,clippingPlanes:plane?.material.clippingPlanes||null,clipShadows:true}));
    pit.position.set((r[0]+r[2])/2,y-deep/2,(r[1]+r[3])/2);pit.receiveShadow=true;pits.push(pit);
  }
  // cut with the plot, and hidden with it
  for(const m of [...lids,...pits]){if(plane)m.layers=plane.layers;group.add(m);}scene.add(group);
  const wells={street,
    // storey: the index of the one shown alone, or null; cut: the building is cut open (section-cut.mjs), which
    // leaves the page's ground whole but takes the basement away under it
    show(storey,cut=false){const alone=storey!==null;closeGround(ground.geometry,cut||alone&&storey!==street);for(const m of lids)m.visible=alone&&storey>street;for(const m of pits)m.visible=storey===street;},
    dispose(){scene.remove(group);for(const m of lids)m.geometry.dispose();for(const m of pits){m.geometry.dispose();m.material.dispose();}}};
  wells.show(null);return wells;
}
