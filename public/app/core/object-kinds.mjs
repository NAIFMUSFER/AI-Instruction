// How a plan's piece is read: which piece its name says, its material, a parking bay's lines
// and a ramp's climb. The list itself is generated/object-library.mjs, written from
// acs_object_library.py; each rule here is the twin of the one of the same name there.
import { ABOUT_THE_NOUN, AFTER_THE_NOUN, ALONE, BAY_WIDTH_M, LIBRARY_WORDS, NEUTRAL, NOT_A_KIND, OBJ_AR, OBJ_LIB, OBJ_MAT, RAMP_MARK_M, STALL_LINE_M, UNSTATED_MAT } from '../generated/object-library.mjs';

const PREFIX='(?:وال|بال|لل|ال|و|ب|ل)?',SUFFIX='(?:ة|ه|ات|ين|ان|ي)?',ARABIC=/[ء-ي]/;
const SPLIT=/[\s_\-/.,،()[\]:+#]+/,COUNTED=/^(?:[0-9٠-٩]+[a-z]?|[a-z])$/,NUMBERED=/^(.*[a-zء-ي])[0-9٠-٩]+$/;
const listed=(table,key)=>Object.hasOwn(table,key);

function singular(word){
  if(word.length>4&&word.endsWith('ies'))return word.slice(0,-3)+'y';
  if(word.length>4&&word.endsWith('ves'))return word.slice(0,-3)+'f';
  if(word.length>4&&['ches','shes','sses','xes'].some(end=>word.endsWith(end)))return word.slice(0,-2);
  return word.length>3&&word.endsWith('s')&&!word.endsWith('ss')?word.slice(0,-1):word;
}
const SAID=Object.fromEntries([...Object.keys(OBJ_LIB).map(k=>[k.replaceAll('_',' '),k]),...Object.entries(OBJ_AR),...Object.entries(LIBRARY_WORDS),
  ...NOT_A_KIND.map(k=>[k,null])].filter(([k])=>!listed(ALONE,k)));
const ENGLISH=Object.fromEntries(Object.entries(SAID).filter(([k])=>!ARABIC.test(k)));
const words=text=>text.split(' ').length;
const NOUNS=Object.keys(SAID).filter(k=>ARABIC.test(k)).sort((a,b)=>words(b)-words(a)||b.length-a.length||(a<b?-1:1))
  .map(k=>[new RegExp('^'+k.split(' ').map(w=>PREFIX+w+SUFFIX).join(' ')+'(?: |$)'),SAID[k]]);

/* The library's kind of a piece, from its kind, else its name; null: unknown, a neutral block of
   its own size. The noun decides: the first word of an Arabic name, the last of an English one,
   with the words that only tell which one left out. */
export function objKind(o){
  const name=String(o?.kind||o?.name||'').trim().toLowerCase();
  if(listed(OBJ_LIB,name))return name;
  let said=name.split(SPLIT).map(w=>w.replace(NUMBERED,'$1')).filter(Boolean);
  if(!said.length)return null;
  if(ARABIC.test(said[0])){
    const text=said.filter(w=>!COUNTED.test(w)).join(' ');
    return NOUNS.find(([pattern])=>pattern.test(text))?.[1]??(listed(ALONE,text)?ALONE[text]:null);
  }
  const about=said.findIndex((w,i)=>i&&ABOUT_THE_NOUN.includes(w));if(about>0)said=said.slice(0,about);
  while(said.length){
    for(let n=Math.min(3,said.length);n>0;n--){
      const before=said.slice(-n,-1),last=said.at(-1);
      for(const word of [last,singular(last)]){
        const text=[...before,word].join(' ');if(listed(ENGLISH,text))return ENGLISH[text];
      }
    }
    const last=said.at(-1),alone=said.length===1&&listed(ALONE,singular(last))?ALONE[singular(last)]:null;
    if(alone||!(COUNTED.test(last)||AFTER_THE_NOUN.includes(last)))return alone;
    said=said.slice(0,-1);
  }
  return null;
}
// The material a piece is drawn in: the one its design states, else its kind's, else grey.
export function objMaterial(o,kind){
  if(o?.mat&&o.mat!==UNSTATED_MAT)return o.mat;
  return listed(OBJ_LIB,kind||'')?OBJ_MAT[kind]||OBJ_MAT[OBJ_LIB[kind][3]]:NEUTRAL;
}
// The painted strips [x, z, width, depth] of a car bay about its middle, or of a row of bays in it.
export function stallLines(w,d,bays){
  const n=Number.isInteger(bays)&&bays>=1&&bays<=200?bays:1,t=Math.min(STALL_LINE_M,w/4,d/4);
  const out=[[0,-d/2+t/2,w,t],[0,d/2-t/2,w,t],[-w/2+t/2,0,t,d-2*t],[w/2-t/2,0,t,d-2*t]];
  const across=Math.abs(w/n-BAY_WIDTH_M)<=Math.abs(d/n-BAY_WIDTH_M);
  for(let i=1;i<n;i++)out.push(across?[-w/2+w*i/n,0,t,d-2*t]:[0,-d/2+d*i/n,w-2*t,t]);
  return out;
}
const level=v=>typeof v==='number'&&Math.abs(v)<1e6?v:null,OPPOSITE={N:'S',S:'N',E:'W',W:'E'};
/* {foot, rise, way} of a ramp: between the two levels its design states, else its height from its
   room's floor. With no stated way up it is only marked on the floor: a way is not invented. */
export function rampClimb(o,h,baseY){
  const low=level(o.from),high=level(o.to),both=low!=null&&high!=null;
  const said=String(o.direction||'').trim().toUpperCase(),down=String(o.down||'').trim().toUpperCase();
  const way=listed(OPPOSITE,said)?both&&low>high?OPPOSITE[said]:said:OPPOSITE[down]||null,rise=Math.max(both?Math.abs(high-low):h,.02);
  return{foot:both?Math.min(low,high):baseY,rise:way?rise:Math.min(rise,RAMP_MARK_M),way};
}
// How high a ramp w x d stands over its foot at (x, z) from its middle.
export function rampTop({rise,way},w,d,x,z){
  return way?rise*({E:x/w,W:-x/w,S:z/d,N:-z/d}[way]+.5):rise;
}
