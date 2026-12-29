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
// flight hangs under a storey shown alone. (The storey on the ground stands on the site, which covers
// what is under it, so its views do not show the steps of a basement's stair.)
export const ARRIVING_M=1.3;
const REACHES_M=.45;   // a last step stands at most this far under the floor it reaches
// parts: [{item, level, room, top}], the drawn parts of stairs (metres in the model); storeys:
// [[index, the height of its floor]]. Returns Map(item -> the index of the storey it comes up to).
export function arrivingParts(parts,storeys){
  const stairs=new Map(),out=new Map();
  for(const part of parts){const key=part.level+'|'+part.room;stairs.has(key)?stairs.get(key).push(part):stairs.set(key,[part]);}
  for(const steps of stairs.values()){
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
