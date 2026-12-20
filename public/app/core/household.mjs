// Optional villa interview. Choices stay in memory until the owner confirms
// the complete change. Only these ordinary Arabic answers travel with the brief.
import {asciiNumberText} from './brief-program.mjs';

// Only text crosses the guest/member handoff. Keep the calculation source
// visible and separate from the exact bedroom count line used by both readers.
export const householdBasis='توزيع الأسرة المعتمد';
export const householdNames={
  household:'تكوين الأسرة', adults:'غرف البالغين', children:'غرف الأبناء',
  elders:'إقامة الأجداد', visitors:'مبيت الضيوف', circulation:'حركة الأسرة'
};
const normalize=s=>asciiNumberText(s).replace(/[أإآ]/g,'ا').replace(/[ً-ْـ]/g,'');
const digits=n=>String(n).replace(/[0-9]/g,d=>'٠١٢٣٤٥٦٧٨٩'[d]);

export function familySize(values){
  const numbers=values.map(s=>asciiNumberText(String(s)).trim()||'0');
  if(numbers.length!==3||!numbers.every(s=>/^\d{1,2}$/.test(s))||!numbers.some(Number))
    throw new Error('اكتب عددًا صحيحًا من ٠ إلى ٩٩ لكل فئة، وشخصًا واحدًا على الأقل.');
  const [adults,boys,girls]=numbers.map(Number);
  return (adults+boys+girls)+' من أفراد الأسرة (بالغون '+adults+'، أولاد '+boys+'، بنات '+girls+')';
}

function members(value){
  return asciiNumberText(value).match(/\(بالغون (\d{1,2})، أولاد (\d{1,2})، بنات (\d{1,2})\)$/)?.slice(1).map(Number);
}
// Suggest a familiar phrase only as an editable, unconfirmed starting point.
// Do not mine names, ages or ambiguous partial mentions from longer stories.
function suggestion(t){
  const pair=/(?:^|[^ء-ي])(?:انا و ?زوجتي|انا و ?زوجي|ام و ?اب|اب و ?ام)(?![ء-ي])/.exec(t);
  if(!pair||/(?:بدون|بلا|لا اريد|ما ابي|ما ابغى|ليس|غير) *$/.test(t.slice(0,pair.index)))return;
  const parts=t.slice(pair.index+pair[0].length).match(/^\s*،?\s*و\s*(ولدين|ولدان|ولد|بنتين|بنتان|بنت)(?![ء-ي])(?:\s*،?\s*و\s*(ولدين|ولدان|ولد|بنتين|بنتان|بنت)(?![ء-ي]))?/);
  if(!parts||/^[ ،]*و[ ]*(?:\d+|اولاد|بنات|ولد|بنت|ابنا|اطفال)/.test(t.slice(pair.index+pair[0].length+parts[0].length)))return;
  const totals=[2,0,0];
  for(const who of parts.slice(1).filter(Boolean)){
    const i=who.startsWith('ولد')?1:2;
    if(totals[i])return;
    totals[i]=who.length===3?1:2;
  }
  return totals;
}

// Reuse only the complete interview rows saved in this version. Do not
// reinterpret free prose or reuse the current, possibly edited input box.
const BY_GROUP='غرفة للأولاد وأخرى للبنات، سرير لكل طفل';
const TWO_SHARING='غرفة مشتركة بسريرين';
const OWN_ROOMS='غرفة مستقلة لكل طفل';
export function confirmedChildBeds(brief){
  if(typeof brief!=='string')return null;
  const lines=asciiNumberText(brief).split(/\r?\n/).map(line=>line.trim());
  const answer=id=>{
    const heading=householdNames[id]+':';
    const found=lines.filter(line=>line.startsWith(heading));
    return found.length===1&&found[0].endsWith('.')?found[0].slice(heading.length,-1).trim():null;
  };
  const composition=answer('household'),sharing=answer('children'),counts=members(composition);
  if(!counts||!counts.some(Boolean)||familySize(counts)!==composition)return null;
  const stated=suggestion(normalize(brief));
  if(stated&&stated.some((n,i)=>n!==counts[i]))return null;
  const [,boys,girls]=counts;
  if(sharing===BY_GROUP&&boys&&girls&&Math.max(boys,girls)===2)return {mode:'groups',boys,girls};
  if(sharing===TWO_SHARING&&boys+girls===2)return {mode:'together',boys,girls};
  if(sharing===OWN_ROOMS&&boys+girls)return {mode:'separate',boys,girls};
  return null;
}

export function householdInterview(original,answers,count,canSetTotal){
  const t=normalize(original);
  const saved=Object.fromEntries(Object.keys(householdNames).filter(k=>answers.has(k)).map(k=>[k,answers.get(k)]));
  const stated=suggestion(t);
  // Prefer a clear, current owner statement to a stale survey. Keep both
  // visible and require a resolution instead of sending contradictory counts.
  const initial=stated||members(saved.household);
  function compositionConflict(value){
    if(!value)return '';
    const counts=members(value);
    if(!counts||!counts.some(Boolean)||asciiNumberText(value)!==familySize(counts))
      return 'راجع تكوين الأسرة. تأكد من أن عدد الأفراد يساوي مجموع البالغين والأولاد والبنات.';
    if(!stated||stated.every((n,i)=>n===counts[i]))return '';
    const describe=([adults,boys,girls])=>'البالغون '+digits(adults)+'، الأولاد '+digits(boys)+'، البنات '+digits(girls);
    return 'في الوصف '+describe(stated)+'. في الإجابات '+describe(counts)+'. حافظنا على وصفك. صحّح الإجابات أو عدّل الوصف قبل التصميم.';
  }
  const elderMention=/اجداد|(?:ال|لل)جد(?:ه|ة|ين|ان)?(?![ء-ي])|جدتي|كبار السن|مسنين|والدت[يى]|والدي|grandparents?|elderly|senior (?:bed)?room/i.test(t);
  const visitorMention=/مبيت|(?:غرف[هة]|جناح)(?: نوم)? (?:لل|ال)?ضيوف|(?:بدون|بلا|دون|ما ابي|لا اريد) (?:ال)?ضيوف|guest ?(?:room|bedroom|suite)/i.test(t);
  const distribution=/لكل (?:واحد|فرد)|غرف[هة] مشترك[هة]|يتشارك|منفصل[هة] لكل/.test(t);
  const adultMention=distribution||/غرف[هة] (?:للكبار|للوالدين|للبالغين|الوالدين)|لكل بالغ/.test(t);
  const childMention=distribution||/غرف(?:[هة]|تان|تين)?(?: نوم)? (?:لل|ال|ل)?(?:اولاد|بنات|ابناء|اطفال|ولدين|بنتين|بنت|ولد|طفل)|لكل (?:ولد|بنت|طفل|ابن)|(?:kids?|children)('?s)? (?:bed)?rooms?/i.test(t);
  // A bathroom count doesn't specify the route to it. Only an actual
  // access/privacy preference makes this question redundant.
  const routeMention=/ممر|خصوصي|مسار|مدخل مستقل|(?:حمام(?:ات)?|دور[هة] مياه) (?:خاص|داخل|قريب|ملاصق|مشترك|يفتح|يطل|لكل)|corridor|privacy|en[- ]?suite/i.test(t);
  const explicitRooms=elderMention||visitorMention||adultMention||childMention;
  const fixed=Number(asciiNumberText(answers.get('villaBedrooms')).trim().split(/\s+/)[0])||
    (/غرف(?:تان|تين) (?:ال)?نوم/.test(t)?2:/غرف[هة] (?:ال)?نوم واحد[هة]/.test(t)?1:count);
  const questions=draft=>{
    const [adults,boys,girls]=members(draft.household)||[0,0,0];
    const kids=boys+girls;
    const steps=[{id:'household',label:'من يسكن في البيت؟',why:'اكتب الأعداد فقط دون أسماء. نحسب الأجداد والضيوف في سؤالين منفصلين. اترك الفئة الفارغة على صفر.'}];
    if(adults&&!adultMention){
      const options=[['غرفة مستقلة لكل بالغ',adults]];
      if(adults===2)options.unshift(['غرفة مشتركة للبالغين',1]);
      if(adults>2)options.push(['غرفة مشتركة لبالغين وغرفة مستقلة لكل بالغ آخر',adults-1]);
      steps.push({id:'adults',label:'كيف نوزّع غرف البالغين؟',why:'عدد البالغين '+digits(adults)+'، اختر ما يناسبكم أو تخطَّ السؤال.',options});
    }
    if(kids&&!childMention){
      const options=[[OWN_ROOMS,kids]];
      if(boys&&girls&&Math.max(boys,girls)===2)options.push([BY_GROUP,2]);
      if(kids===2)options.push([TWO_SHARING,1]);
      if(kids>2)options.push(['غرفة لكل طفلين وسرير لكل طفل، وغرفة منفردة إن بقي طفل',Math.ceil(kids/2)]);
      if(kids===1&&adults)options.push(['سرير للطفل في غرفة أحد البالغين',0]);
      steps.push({id:'children',label:'كيف يفضّل الأبناء النوم؟',why:'عدد الأبناء '+digits(kids)+'، سنحسب الغرف بحسب اختيارك.',options});
    }
    if(!elderMention)steps.push({id:'elders',label:'هل تحتاج غرفة للأجداد أو كبار السن؟',
      why:'وجودها في الأرضي يقلّل الحاجة إلى استخدام الدرج.',options:[
        ['غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات',1],
        ['غرفة في الدور الأرضي',1],['لا حاجة لغرفة للأجداد',0]]});
    if(!visitorMention)steps.push({id:'visitors',label:'هل يبيت الضيوف عندكم؟',why:'المجلس للزيارة ولا يُحسب غرفة نوم.',options:[
      ['غرفة مستقلة قريبة من المدخل',1],['زيارات نهارية فقط بلا مبيت',0]]});
    if(!routeMention)
      steps.push({id:'circulation',label:'ما الأهم في توزيع الممرات والحمامات؟',why:'اختر الأولوية من دون تغيير عدد الحمامات.',options:[
        ['ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف'],
        ['تقليل طول الممرات مع حجب أبواب الحمامات عن الصالة والمدخل']]});
    return steps;
  };
  function allocation(draft){
    let total=0;
    const rooms=[];
    let complete=!!members(draft.household)&&!explicitRooms;
    for(const {id,options} of questions(draft)){
      if(id==='household'||id==='circulation')continue;
      const n=options.find(([value])=>value===draft[id])?.[1];
      if(n==null){complete=false;continue;}
      if(n)rooms.push(householdNames[id]+' · '+digits(n));
      total+=n;
    }
    return {rooms,total,complete};
  }
  // A manual edit or an explicit number in the description always wins,
  // even when a previous survey's calculation source is still in the text.
  const previous=allocation(saved);
  const calculated=canSetTotal&&!count&&answers.get('bedroomBasis')===householdBasis&&
    previous.complete&&previous.total===fixed;
  function review(draft){
    const {rooms,total,complete}=allocation(draft);
    const offer=!!(complete&&total&&canSetTotal&&(!fixed||calculated&&total!==fixed));
    const conflict=compositionConflict(draft.household)||(fixed&&total>fixed&&!offer?
      'اختياراتك تحتاج '+digits(total)+' غرف نوم على الأقل، والعدد المحدد '+digits(fixed)+'. راجع التوزيع أو عدّل العدد في الوصف.':'');
    return {rooms,total,fixed,conflict,complete,setTotal:offer&&!conflict,
      keepBasis:calculated&&complete&&total===fixed};
  }
  // Free edits can supersede an earlier choice (e.g. adding "بدون مبيت").
  // Surface the old line for removal before sending conflicting instructions.
  const active=questions(saved);
  const superseded=Object.keys(saved).find(id=>!active.some(q=>q.id===id));
  return {initial,saved,questions,review,superseded,compositionIssue:compositionConflict(saved.household)};
}
