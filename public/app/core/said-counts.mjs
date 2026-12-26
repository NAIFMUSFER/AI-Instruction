// What a count in the description allows a box of step 1 to hold (core/typed-lines.mjs).
// A count is not always one number for the whole building: «4 غرف نوم على الأقل» is met by five, and
// «الأرضي مواقف وشقتين في كل دور من الأدوار الثلاثة العلوية» is six flats in a building of four
// storeys. Both were asked about as contradictions that were not there (checker, 26 Dec 2026).
import {ABOUT_AFTER,ABOUT_BEFORE,asciiNumberText,AT_LEAST_AFTER,AT_LEAST_BEFORE} from './brief-program.mjs';
import {readResidential} from './residential-program.mjs';

const plain=text=>asciiNumberText(String(text??'')).normalize('NFKC').replace(/[\u064B-\u065F\u0670\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/ى/g,'ي').toLowerCase();
const WORDS={واحد:1,واحده:1,اثنين:2,اثنتين:2,ثلاث:3,ثلاثه:3,اربع:4,اربعه:4,خمس:5,خمسه:5,ست:6,سته:6,سبع:7,سبعه:7,ثمان:8,ثماني:8,ثمانيه:8,تسع:9,تسعه:9,عشر:10,عشره:10};
const COUNT='(\\d{1,3}|'+Object.keys(WORDS).sort((a,b)=>b.length-a.length).join('|')+')';
const count=word=>WORDS[word]??Number(word);
const re=(source,flags='u')=>new RegExp(source,flags);
const START='(?<![\\p{L}\\d.])',END='(?![\\p{L}\\d])';

const FROM=re(START+COUNT+'\\s*(?:الي|حتي|او|[-–—−])\\s*$'),MORE='[يت](?:زيد|تجاوز|تعدي)\\s+(?:عن|علي)\\s+';
const UP_TO=re('^\\s*(?:و\\s*)?لا\\s+'+MORE+COUNT+END);
const AT_MOST_BEFORE=re('(?:لا\\s+(?:'+MORE+'|[يت](?:زيد|تجاوز|تعدي)\\s+)|(?:ال)?حد\\s+(?:ال)?اقصي\\s*:?\\s*|حتي\\s+)$'),AT_MOST_AFTER=re('^\\s*(?:(?:ك|ب)حد\\s+(?:ال)?اقصي|علي\\s+(?:ال)?اكثر|او\\s+اقل|فاقل)');
// The count ``n`` said between ``start`` and ``end`` of the plain words: the least and the most it allows,
// and the words around the number («من 4 إلى» 5، 4 «على الأقل»).
function window(s,start,end,n){
  const before=s.slice(Math.max(0,start-32),start),after=s.slice(end,end+32),from=FROM.exec(before),upTo=UP_TO.exec(after);
  const is=(lo,hi,pre='',post='',number=n)=>({lo,hi,pre,n:number,post});
  if(AT_LEAST_BEFORE.test(before)||AT_LEAST_AFTER.test(after))return is(n,Infinity,'',' على الأقل');
  if(ABOUT_BEFORE.test(before)||ABOUT_AFTER.test(after))return is(0,Infinity,'نحو ');
  if(upTo&&count(upTo[1])>=n)return is(n,count(upTo[1]),'من '+n+' إلى ','',count(upTo[1]));
  if(from&&count(from[1])<n)return is(count(from[1]),n,'من '+count(from[1])+' إلى ');
  if(AT_MOST_BEFORE.test(before)||AT_MOST_AFTER.test(after))return is(0,n,'',' على الأكثر');
  return is(n,n);
}
const NOUN={bedroom:'(?:غرف(?:ه)?\\s+(?:ال)?نوم)',bathroom:'(?:حماما?ت?|دور(?:ه|ات)\\s+(?:ال)?مياه)'};
/** What the words allow of ``kind`` rooms, read as ``n`` by the readers: {lo, hi, shown}, or null. */
export function allowedRooms(text,kind,n){
  if(n==null)return null;
  const s=plain(text),said=[...s.matchAll(re(START+'[وب]?'+COUNT+'\\s*'+NOUN[kind]+END,'gu'))].filter(m=>count(m[1])===n)
    .map(m=>window(s,m.index,m.index+m[0].length,n));
  const {lo,hi,pre,post,n:number}=said.find(w=>w.lo!==w.hi)||{lo:n,hi:n,pre:'',post:'',n};
  return {lo,hi,shown:pre+number+post};
}

// ── the flats of the building ──────────────────────────────────────────────
const FLATS=re(START+'[وب]?(?:(?<two>شقتين|شقتان)|'+COUNT+'\\s*(?:شقق|شقه|وحدات\\s+سكنيه|وحده\\s+سكنيه)|(?<one>شقه))'+END,'gu');
const EACH_FLOOR=re('(?:كل|جميع)\\s+(?:ال)?(?:دور|طابق|ادوار|طوابق)'),MANY_FLOORS=re('(?:الادوار|الطوابق|ادوار|طوابق)\\s+(?:ال)?(?:متكرر|علوي|اخر|باقي|سكني)|باقي\\s+(?:الادوار|الطوابق)');
const ORDINAL='(?:ارضي|اول|ثاني|ثالث|رابع|خامس|سادس|سابع|اخير|علوي)',ONE_FLOOR=re('(?:دور|طابق)\\s+(?:ال)?'+ORDINAL+END+'|(?<![\\p{L}])[وبف]?(?:ي\\s+)?(?:ال|لل)'+ORDINAL+END);
const ABOVE=re('ملحق|سطح|روف|بنتهاوس');
const FLOORS=re(START+'[وب]?(?:(?<two>دورين|دوران|طابقين|طابقان)|'+COUNT+'\\s*(?:ادوار|طوابق|دور|طابق)|(?:الادوار|الطوابق)\\s+(?:ال)?(?<named>'+Object.keys(WORDS).join('|')+'))'+END,'gu');
// A ground floor given to something else than flats.
const USE='(?:مواقف|موقف|محلات|محل|معارض|معرض|مكاتب|تجاري|خدمات|بيلوتي|مدخل|لوبي|بهو|استقبال|مطعم|كافيه|[كجق]راج|مستودع|مستودعات|عياده|عيادات|سوبرماركت|صيدليه|مفتوح)';
const GROUND_USED=re('ارضي\\S*\\s+(?:(?:كله|كامل|كاملا|بالكامل|يكون|عباره\\s+عن|فيه|به)\\s+)*(?:لل?|ل)?(?:ال)?'+USE+'|'+USE+'(?:\\s+\\S+){0,2}\\s+(?:في\\s+|ب|لل|ل)?(?:ال)?(?:(?:دور|طابق)\\s+(?:ال)?)?ارضي');
// «أرضي مواقف وثلاثة أدوار»، «وفوقها 3 أدوار»: the count is of the storeys over the ground floor.
const OVER_GROUND=re('ارضي[^.\\n؛]{0,40}?(?:\\+\\s*|\\sو\\s*|فوق\\S*\\s+)'+COUNT+'\\s*(?:ادوار|طوابق)');
const GROUND_MAYBE=re('محلات|معارض|بيلوتي|تحت\\s+(?:ال)?(?:مبني|عماره|بنايه)|قبو|بدروم|بيسمي?نت');

/** The flats his words give: {each, whole, parts, above} (windows) and the storeys «كل دور» may mean. */
function flatsSaid(text,under){
  const s=plain(text),each=[],whole=[],parts=[],above=[];let past=0,open=false;
  for(const m of s.matchAll(FLATS)){
    const at=m.index,end=at+m[0].length,from=Math.max(past,...['،',',','؛','\n','. '].map(c=>s.lastIndexOf(c,at)+1));
    const head=s.slice(from,at),tail=s.slice(end,end+60).split(/[،,؛\n]|\.(?!\d)|\sو(?!احد)/u)[0];
    const n=m.groups.two?2:m.groups.one?1:count(m[2]),around=head+' | '+tail,one=m.groups.one&&!/^\s*واحده/u.test(tail);
    // «كل شقة»، «شقة 3 غرف» count nothing; «والملحق شقة»، «في كل دور شقة» do.
    if(one&&(/كل\s*$/u.test(head)||!(EACH_FLOOR.test(around)||ABOVE.test(head)||ONE_FLOOR.test(head))))continue;
    past=end;
    const said=window(s,at,end,n);
    if(EACH_FLOOR.test(around))each.push(said);
    else if(ABOVE.test(around))above.push(said);
    else if(ONE_FLOOR.test(around))parts.push(said);
    else if(MANY_FLOORS.test(around)){each.push(said);open=true;}
    else whole.push(said);
  }
  let levels=readResidential(text).levels||null;const named=new Set([...s.matchAll(FLOORS)].map(m=>m.groups.two?2:count(m[2]??m.groups.named)));
  const floors=new Set(named.size>1?named:levels?[levels]:named);
  const without=k=>{if(!levels)return;floors.delete(levels);if(levels-k>0)floors.add(levels-k);};
  const over=OVER_GROUND.exec(s),used=under||GROUND_USED.test(s);
  if(over){floors.clear();floors.add(count(over[1]));if(!used)floors.add(count(over[1])+1);levels=null;}
  else if(used)without(1);
  else if(parts.length)without(parts.length);
  else if(GROUND_MAYBE.test(s)&&levels>1)floors.add(levels-1);
  if(open||MANY_FLOORS.test(s))for(let k=1;k<=(levels||30);k++)floors.add(k);
  return {each,whole,parts,above,levels,floors:floors.size?floors:null};
}
const sum=list=>list.reduce((t,w)=>({n:t.n+w.n,lo:t.lo+w.lo,hi:t.hi+w.hi}),{n:0,lo:0,hi:0});
const within=(n,w,k=1,extra={lo:0,hi:0})=>n>=w.lo*k+extra.lo&&n<=w.hi*k+extra.hi;

/** A typed number of flats against his words. scope: 'total' or 'per_level'; under: he chose to park
 *  under the building. {held: they say it already, said: what they say instead, or ''}: a number they
 *  allow, or one they leave open, is no contradiction. */
export function flatsAgainst(text,units,scope,{under=false}={}){
  const f=flatsSaid(text,under),none={held:false,said:''},w=scope==='per_level'?f.each:f.whole,other=scope==='per_level'?f.whole:f.each;
  const against=({n,pre='',post=''},where)=>({held:false,said:{n,pre,post,where}});
  if(w.some(x=>x.n===units&&x.lo===x.hi))return {held:true,said:''};
  if(w.some(x=>within(units,x)))return none;
  const floors=f.floors?[...f.floors]:null;
  if(scope==='per_level'){
    if(w.length)return against(w[0],'per_level');
    if(!other.length||f.parts.length||f.above.length)return none;
    if(other.some(x=>floors?floors.some(k=>within(units*k,x)):x.n%units===0))return {held:floors?.length===1&&floors[0]===f.levels&&other[0].n===units*f.levels,said:''};
    return against(other[0],'total');
  }
  if(other.length){
    // «كل دور 3 شقق والملحق شقة واحدة»: with the annex's flat, or the storeys' alone.
    const extras=[sum([...f.parts,...f.above]),sum(f.parts)];
    if(!floors||other.some(x=>floors.some(k=>extras.some(e=>within(units,x,k,e)))))
      return {held:floors?.length===1&&floors[0]===f.levels&&!f.above.length&&other[0].n*f.levels===units,said:''};
    return w.length?against(w[0],'total'):against(other[0],'per_level');
  }
  if(w.length)return f.parts.length||f.above.length?none:against(w[0],'total');
  if(f.parts.length&&f.levels&&f.parts.length>=f.levels&&!f.above.length){
    const all=sum(f.parts);return within(units,all)?{held:all.n===units,said:''}:against({n:all.n},'total');
  }
  return none;
}
