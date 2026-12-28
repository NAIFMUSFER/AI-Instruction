/* The drawn parts of a stair, in the visitor's studio, the member's studio and the account's own
   viewer: which mesh is one, and which of them are seen with the storey they come up to. */
// What a walker climbs or keeps off as a stair: a tread, landing or rail of a stair object (acs_stair),
// of a stair room's stair (acs_stair_room), or of an object with a stair in its name.
export function walkedStair(name,extras){
  const parts=String(name||'').split('|');
  if(parts[0]!=='OBJ')return false;
  return Boolean(extras?.acs_stair||extras?.acs_stair_room)||/stair|درج|سلم/i.test(parts.slice(3).join('|'));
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
// flight hangs under a storey shown alone. The storey on the ground stands on the site, which covers
// what is under it: a basement's stair adds nothing to it.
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
    if(to&&to[0]!==0)for(const s of steps)if(s.top>=to[1]-ARRIVING_M)out.set(s.item,to[0]);
  }
  return out;
}
