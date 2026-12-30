// Locally derived questions only. The plain answer lines travel with the existing
// brief through sign-in, draft recovery and both generators. Never infer compliance.
import {asciiNumberText, analyzeBrief, dimensionMentions, landUnlike, NEGATION, NOT_NEEDED, requirementLabel, splitBedroomTotal, statedRooms, unclearItems} from './brief-program.mjs';
import {blank, norm, opensWithAnd, ownWords, saidParts, saysNo} from './said-parts.mjs';
import {householdBasis,householdInterview,householdNames} from './household.mjs';

const names = {
  ...householdNames,
  villaLevels:'أدوار الفيلا', villaBedrooms:'إجمالي غرف النوم', bedroomBasis:'أساس عدد الغرف',
  frontage:'ضلع الشارع', scope:'نطاق الشقق', dining:'استخدام غرفة الطعام',
  route:'طريق الضيوف', boundary:'حدود الأرض', height:'ارتفاع السور',
  people:'بوابات المشاة', cars:'بوابات السيارات', docks:'الاستلام والشحن', offices:'توزيع المكاتب',
  forklift:'عدد الرافعات', dimensionScope:'نطاق القياس', measureUnit:'وحدة القياس',
  streetSide:'جهة الشارع', majlis:'مجالس الضيوف', annexPlace:'مكان الملحق'
};
const prefix = id => names[id] + ': ';
const plain = s => asciiNumberText(s).replace(/[ً-ْـ]/g,'').replace(/[أإآ]/g,'ا');
const children = {boundary:['height','people','cars'], dining:['route']};

// As in acs_site_features, a parking count or the width of a nearby gate
// must never answer the question about the height of the boundary.
const boundaryNoun='(?:سور|سياج)ا?(?![ء-ي])';
const localRail=new RegExp(boundaryNoun+'(?=\\s+(?:(?:حول|على|عند)\\s+)?(?:ال|لل|ل)?(?:مسبح|سطح|درج|شرف[ةه]|سلم|بلكون[ةه])(?![ء-ي]))','g');
const boundaryPlace='(?:\\s+(?:ال)?خارجي)?(?:\\s+(?:على حدود|حول|محيط)\\s+(?:ال)?ارض)?';
const without='(?:بدون|بلا|دون|من غير|لا اريد|مابي|مابغى|ما\\s*(?:ابي|ابغى|نبي))';
const partialSides='(?:(?:من|على)\\s+)?(?:(?:3|ثلاث[ةه]?)\\s+(?:جهات|اضلاع)|جهتين|جهتان|ضلعين|ضلعان'+
  '|جه[ةه] واحد[ةه]|ضلع واحد|(?:ال)?(?:جانبين|جوانب)(?: والخلف)? فقط)';
const notPartial=new RegExp('(?:^|[^ء-ي])و?'+without+'\\s+(?:ال)?'+boundaryNoun+'\\s+(?:ال)?جزئيا?(?![ء-ي])','g');
const partialBoundary=new RegExp('(?:^|[^ء-ي])و?ب?(?:ال)?'+boundaryNoun+boundaryPlace+'\\s+(?:(?:ال)?جزئيا?|'+partialSides+')(?![ء-ي])'+
  '|(?:^|[^ء-ي])و?'+without+'\\s+(?:ال)?'+boundaryNoun+'\\s+(?:ال)?(?:امامي|خلفي|جانبي)(?![ء-ي])'+
  '|\\b(?:partial (?:boundary wall|fence)|(?:no|without a) front (?:boundary wall|fence))\\b','i');
// «سور أمامي», «سور من الأمام فقط»: a wall on that side alone, never drawn as one round the land.
const oneSideWall=/(?:^|[^ء-ي])و?ب?(?:ال)?(?:سور|سياج)ا?\s+(?:(?:ال)?خارجي\s+)?(?:(?:ال)?(?:امامي|خلفي|جانبي)(?![ء-ي])|[^،,.؛\n]{0,30}(?:امام|خلف|واجه[ةه]|جانب|شارع|يمين|يسار|شمال|جنوب|شرق|غرب)[^،,.؛\n]{0,8}\s+فقط)/;
const partialNote='السور الجزئي يحتاج رسمًا منفصلًا. يبقى طلبك في الوصف، ولن يظهر السور الجزئي في المخطط أو المجسّم.';
const heightSubject=boundaryNoun+boundaryPlace+'(?:\\s+(?:(?:ال)?جزئيا?|'+partialSides+'|كاملا?))?';
const boundaryHeight=new RegExp(
  '(?:^|[^ء-يa-z0-9])(?:و?ب?(?:ال)?'+heightSubject+'\\s*(?:ب?ارتفاع(?:ه)?\\s*)?'+
  '|و?ارتفاع\\s+(?:ال)?'+heightSubject+'\\s*|(?:boundary wall|fence)\\s+(?:height\\s*)?)'+
  '[:=]?\\s*\\d{1,4}(?:[.،,]\\d+)?\\s*(?:مترا?|امتار|م|m|سم|cm|مم|mm)(?![\\p{L}\\p{N}²])','iu');
const noBoundary=new RegExp('(?:^|[^ء-ي])و?'+without+'\\s+(?:(?:ال)?'+boundaryNoun+'|احاطة(?![ء-ي]))'+
  '|(?:^|[^ء-ي])(?:ال)?ارض مفتوح[ةه](?=\\s*(?:[،,.؛]|$))|\\b(?:no|without(?: a)?)\\s+(?:fence|boundary wall)\\b','i');

// The on-device generators draw the requested building, without a perimeter.
// Keep the guest handoff and the saved "not drawn" list in agreement. Ignore a
// decision's heading («بوابات السيارات: بدون بوابة سيارات.»), railings,
// loading doors and mentions of an existing gate used to locate something.
const boundaryContext=text=>text.replace(/[ \t]+/g,' ').replace(localRail,' ').replace(notPartial,' ');
const siteNoun=/(?<![\p{L}\p{N}])و?(?:لل|[بل]?(?:ال)?)(?:(?<wall>سورا?|سياجا?|اسوار|مسور[ةه]?|محاط[ةه]? بجدار)|بواب(?:[ةه]|تين|تان|ات))(?![\p{L}\p{N}])|\b(?:(?<fence>fence|(?:perimeter|boundary) wall)|(?:pedestrian|vehicle|car|site|entrance) gates?)\b/giu;
const gateUse=/^ (?:لل|ال|ل)?(?:مشا[ةه]|سيار(?:ات|[ةه])|مركبات|شاحنات|ارض|سور|خارجي[ةه]|رئيسي[ةه])(?![ء-ي])/;
const loadingDoor=/^ (?:لل|ال|ل)?(?:تحميل|تفريغ|شحن|استلام|تنزيل)/;
const nearby=/(?:بالقرب من|قريب[ةه]? من|بجانب|بجوار|مقابل|جه[ةه]|عند|عن|near|beside|opposite) *(?:ال|the)?$/i;
const negatedSite=new RegExp('(?<![\\p{L}\\p{N}])(?:'+NEGATION+'|دون|و?لا (?:اريد|نريد|ابي|نبي|احتاج|نحتاج|حاج[ةه]|داعي)|ولا|0)(?: (?:اي|a|the))?$','iu');
const excludedSite=new RegExp('^ *[:=]? *(?:'+NOT_NEEDED+'|0(?![.,][0-9]))(?![ء-ي0-9])','iu');
export function localAccessRequest(text){
  const t=boundaryContext(plain(text))
    .replace(/^(?:عدد )?بوابات (?:ال)?(?:مشا[ةه]|سيارات) *[:=] *(?=بدون|بواب)/gm,'');
  const partial=partialBoundary.test(t);
  let wall=partial,gate=false,mentioned=wall,excludedWall=false,excludedEnd=-1;
  for(const match of t.matchAll(siteNoun)){
    const before=t.slice(Math.max(0,match.index-48),match.index).trimEnd();
    if(nearby.test(before))continue;
    const end=match.index+match[0].length;
    const tail=t.slice(end,end+48);
    const boundary=match.groups.wall||match.groups.fence;
    const after=boundary?tail:tail.replace(gateUse,'');
    if(!boundary&&loadingDoor.test(after))continue;
    mentioned=true;
    // «بدون سور وبوابات» excludes both. «بدون سور مع بوابة» asks
    // for a separate gate. Do not carry the negation across a new clause.
    const joined=excludedEnd>=0&&match.index-excludedEnd<=6&&
      (match[0].startsWith('و')?/^ *$/:/^ (?:او|و) $/).test(t.slice(excludedEnd,match.index));
    if(joined||negatedSite.test(before)||excludedSite.test(after.replace(/ة/g,'ه'))){
      if(boundary)excludedWall=true;
      excludedEnd=end+tail.length-after.length;
      continue;
    }
    if(boundary)wall=true;
    else gate=true;
  }
  return {mentioned,wall,partial:partial||wall&&oneSideWall.test(t),gate,excludedWall,label:wall?(gate?'السور والبوابات':'السور'):(gate?'بوابات الأرض':'')};
}

const flatScopeOptions=[
  ['المبنى كله','عدد الشقق المذكور إجمالي لكامل المبنى','total'],
  ['كل دور','عدد الشقق المذكور لكل دور','per_level'],
];
function flatQuantity(text){
  const counts=[...text.matchAll(/(\d+)[ \t]*(?:شقق|شق[ةه]|apartments?)(?![\p{L}\p{N}])/giu)];
  if(counts.length!==1)return null;
  const [count]=counts;
  const before=text.slice(Math.max(0,count.index-50),count.index).trimEnd();
  const after=text.slice(count.index+count[0].length).trimStart();
  if(count[1].length>4||/(?:\d[.،,]|[-–—/−]|الى|الي|او|حوالي|تقريبا|بين|بدون|ما ابي|ما ابغى|لا اريد)$/.test(before))return null;
  // «٦ شقق، لكل شقة ...» says nothing about how often six repeats.
  // Apply only the scope attached to the flat count itself.
  if(/(?:(?:في\s*كل|بكل|لكل|كل)\s+(?:دور|طابق)(?:\s+(?:فيها?|بها?))?|ب(?:الدور|الطابق)|(?:اجمالي|مجموع)(?: عدد)?(?: الشقق)?|total|per (?:floor|storey))\s*[:=]?$/i.test(before)||
     /^(?:(?:في\s*كل|بكل|لكل|كل)\s+(?:دور|طابق)|(?:في |ب|ل)?ال(?:دور|طابق)|ب?(?:ال)?(?:اجمال|مجموع)|(?:ل|في )?كامل المبنى|بالمبنى كله|per (?:floor|storey)|total)/i.test(after))
    return null;
  return Number(count[1]);
}

// A restored brief can be passed to the on-device apartment builder
// without the dialog. Honour the same explicit choice on that path too.
export function confirmedFlats(text){
  if(!text?.includes(prefix('scope')))return null;
  const {original,answers,repeated}=splitDecisions(text);
  const scope=flatScopeOptions.find(([,v])=>v===answers.get('scope'))?.[2];
  const n=flatQuantity(plain(original));
  return !repeated.has('scope')&&scope&&n?{scope,n}:{invalid:true};
}

// Only replace the line identified by the question. Repeated or manually
// conflicting statements stay visible for the owner to resolve.
export function splitDecisions(text) {
  // Clients frequently append a new paragraph after answering. Keep complete
  // rows associated with their questions without swallowing later free text.
  const lines=text.split('\n'), answers=new Map(), rows=new Map(), repeated=new Set();
  const byPrefix=new Map(Object.keys(names).map(id=>[prefix(id),id]));
  for(let i=1;i<lines.length;i++){
    const line=lines[i].trimEnd();
    const id=byPrefix.get(line.slice(0,line.indexOf(': ')+2));
    if(!id||!line.endsWith('.')||line.length<=prefix(id).length+1)continue;
    if(rows.has(id))repeated.add(id);
    rows.set(id,i);
  }
  const used=new Set();
  for(const [id,i] of rows){
    if(repeated.has(id))continue;
    answers.set(id,lines[i].trimEnd().slice(prefix(id).length,-1));
    used.add(i);
  }
  return {original:lines.filter((_,i)=>!used.has(i)).join('\n'),answers,repeated};
}

// A plot of land someone could own, in metres: outside it he most likely gave another measure.
const LAND_SIDE=[4,2000], LAND_AREA=[40,4000000];
// «20 في 25» or «400 متر», typed as the answer to the land's size. Two numbers are its sides only when he joins
// them as sides: «600 متر على شارع 15» and «من 400 إلى 500» are asked again, never made into another land.
function landAnswer(value){
  const n='(\\d+(?:\\.\\d+)?)', side=n+' ?(?:م|متر|مترا|امتار|m)?', area=n+' ?(?:م2|م²|m2|m²|م مربع|متر مربع|م|متر|مترا|m)?', named='(?:ب|و)?(?:ال)?(?:عرض|طول|عمق)\\S* ';
  const s=plain(value).toLowerCase().replace(/ة/g,'ه').replace(/(\d)[٬,،](?=\d{3}(?!\d))/g,'$1').replace(/(\d)[٫,،](?=\d)/g,'$1.').replace(/[\s:]+/g,' ').trim()
    .replace(/(\d+) ?(?:متر )?و ?نصف?(?!\p{L})/gu,'$1.5').replace(/^(?:(?:ال)?(?:ارض|مقاس|مساح|ابعاد)\S* )+/,'').replace(/^(?:حوالي|تقريبا|نحو) | ?تقريبا$/g,'');
  const within=(v,[a,b])=>v>=a&&v<=b;
  const pair=s.match(new RegExp('^'+side+' ?(?:×|x|\\*|في|/) ?'+side+'(?: ?= ?'+area+')?$'))||s.match(new RegExp('^'+named+side+' '+named+side+'$'));
  if(pair){
    const sides=[Number(pair[1]),Number(pair[2])];
    if(sides.every(v=>within(v,LAND_SIDE))&&(!pair[3]||Math.abs(pair[3]-sides[0]*sides[1])<=sides[0]*sides[1]*0.01))return 'الأرض '+sides.join(' × ')+' م';
  }
  const one=s.match(new RegExp('^'+area+'$'));
  if(one&&within(Number(one[1]),LAND_AREA))return 'الأرض '+Number(one[1])+' م²';
  throw new Error('اكتب مقاس الأرض وحده: الضلعين بالمتر مثل ٢٠ × ٢٥، أو المساحة مثل ٤٠٠. وبقية التفاصيل مكانها الوصف.');
}
const LAND_CHOICE=/^(?:الأرض|المبنى) \d+(?:\.\d+)? × \d+(?:\.\d+)? م$|^الأرض \d+(?:\.\d+)? م²$/;

export function decide(text,id,value) {
  // Two things he wrote that cannot both hold: his choice takes the other one out of the description.
  // Every answer he gave stays on its line, wherever in the text it stands.
  if (id==='clash') return [value,...[...splitDecisions(text).answers].map(([k,v])=>prefix(k)+v+'.')].join('\n');
  if (!Object.hasOwn(names,id)) throw new Error('سؤال غير معروف.');
  const {original,answers} = splitDecisions(text);
  if ((id==='villaLevels'||id==='villaBedrooms') && value) {
    const n=asciiNumberText(value).trim();
    if(!/^[1-9]\d{0,3}$/.test(n))throw new Error('اكتب عددًا صحيحًا أكبر من صفر.');
    if(id==='villaLevels')value=n==='1'?'دور واحد':n==='2'?'دوران':n+(Number(n)<=10?' أدوار':' دور');
    else value=n+(Number(n)>=3&&Number(n)<=10?' غرف نوم':' غرفة نوم');
  }
  if(id==='dimensionScope'&&value&&!LAND_CHOICE.test(value))value=landAnswer(value);
  if (id==='forklift' && value) {
    value=asciiNumberText(value).trim();
    if(!/^[1-9]\d{0,3}$/.test(value))throw new Error('اكتب عدد الرافعات رقمًا صحيحًا أكبر من صفر.');
  }
  if (id==='offices' && /^\d+$/.test(asciiNumberText(value||'').trim())) {
    const count=asciiNumberText(value).trim();
    if(!/^[1-9]\d{0,3}$/.test(count))throw new Error('اكتب عدد المكاتب رقمًا صحيحًا أكبر من صفر.');
    value=count+' مكاتب';
  }
  if(value && ['height','people','cars'].includes(id)){
    // Keep detailed descriptions as written. Give a number typed on its
    // own a unit or a noun so both designers and the plan review read it.
    const n=asciiNumberText(value).trim().replace(/[,،]/g,'.');
    if(/^[+-]?[\d.]+$/.test(n)){
      if(id==='height'){
        if(!/^\d+(?:\.\d+)?$/.test(n)||!(Number(n)>0&&Number(n)<=6))
          throw new Error('اكتب ارتفاع السور بالمتر. يدعم الرسم ارتفاعًا أكبر من صفر وحتى ٦ أمتار.');
        value=Number(n)+' م';
      }else{
        if(!/^\d{1,4}$/.test(n))throw new Error('اكتب عدد البوابات رقمًا صحيحًا، أو صفرًا إذا لم ترد بوابة.');
        const noun=id==='people'?'مشاة':'سيارات';
        value=Number(n)===0?'بدون بوابة '+noun:Number(n)===1?'بوابة '+noun+' واحدة':
          Number(n)===2?'بوابتان لل'+noun:Number(n)+' بوابات '+noun;
      }
    }
  }
  // A direct count selection pins the total, even when the new value
  // happens to match the family's previous calculation.
  if(id==='villaBedrooms')answers.delete('bedroomBasis');
  if(id==='dimensionScope' && value?.startsWith('المبنى ') && !dimensionMentions(original).some(d=>d.scope==='site'))
    answers.delete('frontage');
  if (answers.get(id) !== value) for (const child of children[id] || []) answers.delete(child);
  if (value) answers.set(id,value.replace(/[\r\n]+/g,' ').trim());
  else answers.delete(id);
  return [original,...[...answers].map(([k,v]) => prefix(k)+v+'.')].join('\n');
}

// Sorting his words is for showing them: an error in it never stops him. Every line of his is then shown as one not understood.
const sortedParts=text=>{
  try{return saidParts(text);}
  catch(error){console.error('said-parts',error);return {parts:[],unread:String(text).split('\n').map(line=>line.trim()).filter(Boolean),guesses:[]};}
};

// ``settled``: the contradictions he said are none («كلاهما صحيح»).
export function reviewBrief(text,{units,unitsScope,levels,landKnown=false,settled}={}) {
  const {original,answers,repeated} = splitDecisions(text);
  const t=plain(original), questions=[], facts=[], warnings=[], conditions=[];
  const said=sortedParts(original), has=(...ids)=>said.parts.some(p=>p.ids.some(id=>ids.includes(id)));
  const ask=(id,label,why,options,extra={})=>{
    const answer=answers.get(id);
    const selected=id==='villaLevels'||id==='villaBedrooms'?
      (answer==='دور واحد'?'1':answer==='دوران'?'2':answer?asciiNumberText(answer).trim().split(/\s+/)[0]:undefined):answer;
    questions.push({id,label,why,options,answer,selected,...extra});
  };
  const analysis=analyzeBrief(original);
  // Preserve the owner's constraint, with its negation. A quote isn't a measurement.
  for(const clause of original.split(/(?<!\p{N})[،,]|[،,](?!\p{N})|[؛\n]/u)) {
    if(clause.trim().length>160)continue;
    const quote='«'+clause.trim()+'»';
    // Preserve the whole clause including «ما أبي» and «بدون». These are
    // verbatim owner statements for the summary, not inferred requirements.
    const explicit=/بواب|موقف|(?:^|[^ء-ي])و?ب?(?:ال)?(?:سور|سياج)|مقلط|باب مباشر|ممر (?:ضيوف )?خاص|بدون (?:ال)?(?:مجلس|مسبح)|\b(?:fence|boundary wall)\b/i.test(clause);
    if(explicit)conditions.push(quote);
  }
  const dims=dimensionMentions(original);
  const own=dims.length;
  // An owner may give the plot as «عرضها … وعمقها …» and the footprint
  // as a pair, or vice versa. Read the two scopes independently. Never
  // construct a rectangle from a single side or from different scopes.
  const stated=metric=>analysis.candidates.filter(c=>c.metric===metric&&c.source==='requested');
  const named=new Set();
  for(const scope of ['site','building']){
    if(dims.some(d=>d.scope===scope))continue;
    const widths=stated(scope+'_width_m'),depths=stated(scope+'_depth_m');
    if(widths.length!==1||depths.length!==1)continue;
    const [w,d]=[widths[0],depths[0]];
    if(!(w.expected>0&&d.expected>0))continue;
    const refs=[w,d].sort((a,b)=>a.source_span.start-b.source_span.start);
    const quote=[...new Set(refs.map(c=>c.evidence))].join(' · ');
    dims.push({scope,unit:'m',sides:[w.expected,d.expected],quote});
    named.add(w);
    named.add(d);
  }
  // He gave the land's size as an answer: two sides are the plot itself, an area is only said.
  const landSaid=!dims.length&&!analysis.site_area_m2&&answers.get('dimensionScope')||'';
  const landSides=landSaid.match(/^الأرض (\d+(?:\.\d+)?) × (\d+(?:\.\d+)?) م$/);
  if(landSides)dims.push({scope:'site',unit:'m',sides:[Number(landSides[1]),Number(landSides[2])],quote:landSaid});
  for(const dim of dims) {
    if(dim.quote===landSaid)continue;
    const name={site:'الأرض',building:'المبنى',unknown:'قياس يحتاج تحديد الأرض أو المبنى'}[dim.scope];
    facts.push(name+' · '+dim.quote+(dim.unit?'':' (الوحدة غير مذكورة)'));
  }
  for(const c of analysis.candidates) {
    if (named.has(c)||dims.some(d=>d.quote===c.evidence)) continue;
    facts.push(requirementLabel(c)+' · '+(c.shown || c.evidence)+(c.source==='inferred'?' (تفسير مقترح)':''));
  }
  const villa=/(?:^|[^\p{L}])(?:ال)?(?:فيل{1,2}ا|فل[هة]|villa)(?=$|[^\p{L}])/iu.test(t) &&
    !/(?:بدون|بلا|دون|مو|ليس|ما ابي|لا اريد|داخل)\s+(?:ال)?(?:فيل{1,2}ا|فل[هة])|عمارة|شقق|مستودع|دبلكس|فلل|\b(?:inside|within|without|not|no) (?:a |the )?villa\b|\b(?:apartments?|warehouse|duplex|villas)\b/i.test(t);
  // If the plot or footprint was already named, ask only about metres.
  // Bind the answer to both sides so changing a number invalidates it.
  const single=villa&&own===1&&dims[0].scope!=='unknown'&&!dims[0].unit?dims[0]:null;
  let confirmedUnit=false;
  if(single){
    const name=single.scope==='site'?'الأرض':'المبنى';
    const size=single.sides.join(' × ');
    confirmedUnit=answers.get('dimensionScope')===name+' '+size+' م';
    ask('dimensionScope','هل أبعاد '+name+' '+size+' بالمتر؟',
      'ذكرت '+name+' دون وحدة القياس. إذا قصدت وحدة أخرى أضفها إلى وصفك.',
      [['نعم، بالمتر',name+' '+size+' م']],{required:true,unitOnly:true});
  }
  const unknown=dims.filter(d=>d.scope==='unknown');
  // A single scope decision may only disambiguate one pair, never the next
  // unrelated room or another pair in a mixed description.
  const scoped=dims.map(d=>{
    if(single)return confirmedUnit?{...d,unit:'m'}:d;
    if(d.scope!=='unknown'||unknown.length!==1)return d;
    const choice=answers.get('dimensionScope');
    if(!['الأرض','المبنى'].some(name=>choice===name+' '+d.sides.join(' × ')+' م'))return d;
    const scope=choice?.startsWith('الأرض ')?'site':choice?.startsWith('المبنى ')?'building':'unknown';
    return scope==='unknown'?d:{...d,scope,unit:'m'};
  });
  const footprint=scoped.find(d=>d.scope==='building');
  const site=scoped.find(d=>d.scope==='site');
  let conflict='';
  const area=pair=>pair.sides[0]*pair.sides[1];
  const round=n=>Number(n.toFixed(3));
  const statedArea=analysis.site_area_m2?.value;
  const chosen=scoped.find((d,i)=>dims[i].scope==='unknown'&&d.scope!=='unknown');
  if(chosen&&scoped.some(d=>d!==chosen&&d.scope===chosen.scope&&d.unit&&
    [...d.sides].sort((a,b)=>a-b).some((v,i)=>Math.abs(v-[...chosen.sides].sort((a,b)=>a-b)[i])>1e-6))){
    conflict='اخترت قياسًا آخر '+(chosen.scope==='site'?'للأرض':'للمبنى')+' يختلف عن الوصف. راجع نطاق القياس أو عدّل الأبعاد قبل التصميم.';
    warnings.push(conflict);
  }
  if(statedArea>0){
    facts.push('مساحة الأرض · '+analysis.site_area_m2.evidence);
    let areaWarning='';
    // «300 م² قابلة للزيادة إلى 400»: any land up to the limit he said is right.
    const {max,bound}=analysis.site_area_m2;
    if(site?.unit&&landUnlike(analysis.site_area_m2,area(site)))
      areaWarning='مساحة الأرض المذكورة '+statedArea+' م²'+(max?' (وحتى '+max+' م²)':'')+'، لكن أبعادها تعطي '+round(area(site))+' م². راجع المساحة والأبعاد قبل التصميم.';
    else if(!site&&footprint?.unit&&(bound!=='about'||max)&&area(footprint)>(max??statedArea)+1e-6)
      areaWarning='مساحة الأرض '+(max?'حتى '+max:statedArea)+' م² ومساحة مستطيل المبنى '+round(area(footprint))+' م². الزيادة '+round(area(footprint)-(max??statedArea))+' م² قبل الارتدادات. راجع القياسات أو وضّح شكل المبنى.';
    if(areaWarning){
      warnings.push(areaWarning);
      // The bounding rectangle of an irregular site need not be its area.
      if(!/شبه منحرف|غير منتظم|على شكل|مشطوف|مثلث|irregular|trapezoid/i.test(t))conflict||=areaWarning;
    }
  }
  if(!conflict && footprint && site){
    const unitAnswer=answers.get('measureUnit');
    const ambiguous=Boolean(footprint.unit)!==Boolean(site.unit);
    if(ambiguous){
      ask('measureUnit','هل القياس غير المسمّى بالمتر؟','لا يمكن مقارنة القياسَين قبل معرفة الوحدة.',
        [['نعم، بالمتر','القياس غير المسمّى بالمتر']],{required:true});
      if(!unitAnswer)warnings.push('إذا كانت الوحدة مختلفة فاكتبها بجوار القياس في الوصف.');
    }
    if(!ambiguous||unitAnswer){
      const diff=area(footprint)-area(site);
      const metric=site.unit||unitAnswer;
      const unit=metric?' م²':' وحدة مربعة';
      const caveat=metric?'':'إذا كانت القياسات بالوحدة نفسها، ';
      if(diff>0.000001)
        conflict=caveat+'مساحة الأرض '+round(area(site))+unit+' ومساحة المبنى على الأرض '+round(area(footprint))+unit+'. الزيادة '+round(diff)+unit+
          ' قبل الارتدادات. عدّل القياسات أو وضّح الوحدة في الوصف. لن نقلّص المبنى تلقائيًا.';
      else if([...footprint.sides].sort((a,b)=>a-b).some((v,i)=>v>[...site.sides].sort((a,b)=>a-b)[i]+1e-6))
        warnings.push(caveat+'أبعاد المبنى لا تتّسع بمحاذاة أضلاع الأرض حتى بعد تبديل الطول والعرض. راجع اتجاه المبنى وحدود الأرض قبل الرسم.');
      else if(Math.abs(diff)<1e-6 && /(?<!م)ساحة|حوش|فناء خارجي|truck yard/i.test(t) && !/(?:بدون|دون|بلا) (?:ال)?(?:ساحة|حوش|فناء)/.test(t))
        conflict=caveat+'يشغل المبنى كامل الأرض ولا تظل مساحة للساحة الخارجية المطلوبة. حدّد أبعادًا مختلفة للمبنى أو راجع طلب الساحة.';
      if(conflict)warnings.push(conflict);
    }
  }
  const street=(t+'\n'+plain(answers.get('streetSide')||'')).match(/(?:ال)?شارع\s*(?:من\s*)?(?:ال)?(شرق|غرب|شمال|جنوب)/);
  const plot=site || scoped.find(d=>d.scope==='unknown');
  if(street && plot && plot.sides[0]!==plot.sides[1] && !/ضلع.{0,16}شارع|واجه[هة].{0,10}\d|شارع.{0,12}ضلع|على الضلع\s+\d/.test(t)){
    ask('frontage','أي ضلع على الشارع ال'+street[1]+'ي؟','يحدد موقع المدخل واتجاه الواجهة. اختر الطول بالمتر.',
      plot.sides.map(s=>[s+' م','الضلع بطول '+s+' م على الشارع ال'+street[1]+'ي']));
  }
  for(const q of clashes(original,said.parts,analysis,settled))questions.push({id:'clash',...q});
  const inside=/(?:شقة داخل|داخل (?:عمارة|فيلا|مبنى|مجمع|مول|مركز تجاري)|مستودع صغير داخل)/.test(t);
  const plotted=(villa||STANDS_ALONE.test(t))&&!inside;
  // «عندي أرض …»، «شقتين فوق بعض ومحلات تحت»: a building on its own land too, though he did not name it
  const lot=plotted||(!inside&&(has('land')||(has('flats')&&has('shops','levels'))));
  const landTold=said.parts.filter(p=>p.ids[0]==='land'&&!p.negated).flatMap(p=>plain(p.quote).match(/\d+(?:\.\d+)?/g)||[]).map(Number);
  // «على زاوية شارعين مساحتها ٥٢٥»، «ارض مساحتها ستمية متر»: said beside another name, or in words
  const wholeText=norm(original);
  const landGiven=landTold.length||/(?:^|\s)علي\s(?:مساحه\s)?[0-9]{3,}\s?(?:متر|م)(?!\p{L}|\s+(?:من|عن)\s)|[0-9]\s?(?:متر|م)\sارض(?!\p{L})|(?:^|\s)(?:[وف]?(?:ال)?|[بل](?:ال)?|لل)(?:ارض|قطعه)(?:ي|نا|ها|ه)?\s(?:\S+\s){0,3}?[0-9][0-9.,]{2,}\s?(?:متر|م)(?!\p{L})/u.test(wholeText)||said.parts.some(p=>!p.negated&&(p.ids[0]==='corner'&&(plain(p.quote).match(/\d{2,}/g)||[]).some(v=>v>=40)||
    ['land','corner'].includes(p.ids[0])&&/(?:^|\s)\S*(?:ميه|مايه|مئه|ميتين|الف|الفين|الاف)(?=\s|$)|(?:طول|عرض|عمق)\S*\s.{0,30}متر/.test(norm(p.quote))));
  if(lot&&!landKnown&&!own&&!(statedArea>0)&&!landGiven&&!has('size'))
    ask('dimensionScope','كم مقاس الأرض؟','أهم رقم في التصميم. اكتب الضلعين مثل ٢٠ × ٢٥، أو المساحة وحدها مثل ٤٠٠ متر.',[]);
  if(unknown.length===1){
    const size=unknown[0].sides.join(' × ')+' م';
    ask('dimensionScope','قياس '+unknown[0].sides.join(' × ')+' للأرض أو للمبنى؟',
      'نحتاج نفرّق بين حدود الأرض وما سيشغله المبنى. إذا كانت الوحدة غير المتر، اكتبها في الوصف.',
      [['الأرض بالمتر','الأرض '+size],['المبنى بالمتر','المبنى '+size]],{required:true});
  }else if(unknown.length>1){
    conflict='اكتب بجوار كل قياس هل يخص الأرض أم المبنى، وحدّد الوحدة.';
    warnings.push(conflict);
  }
  const n=flatQuantity(t);
  const floors=Number(analysis.candidates.find(c=>c.metric==='level_count')?.expected || levels);
  if(n>0 && (Number(units)!==n || !['per_level','total'].includes(unitsScope) || answers.has('scope'))){
    ask('scope',n+' شقق للمبنى كله أو لكل دور؟','العدد يغيّر توزيع المساحة والمداخل.',
      flatScopeOptions,{n,floors,required:true});
  }
  if(lot&&!has('street')&&!/شمال|جنوب|شرق|غرب|واجه[هة]|شارع|\b(?:north|south|east|west|street|facing)/i.test(t))
    ask('streetSide','على أي جهة الشارع؟','يحدد موقع المدخل والواجهة. إذا كانت الأرض على أكثر من شارع فاكتبها.',
      [['شمال','الشارع شمالي'],['جنوب','الشارع جنوبي'],['شرق','الشارع شرقي'],['غرب','الشارع غربي']]);
  // A villa's overall program before the boundary. Never make an optional answer
  // a default or a per-storey count.
  if(villa){
    if(!analysis.candidates.some(c=>c.metric==='level_count')&&(!Number(levels)||answers.has('villaLevels'))&&!/دور(?!ة مياه)|طابق|طوابق|الارض[يى]|قبو|ملحق|ادوار|\b(?:floors?|storeys?|stories|story|basement)\b/i.test(t))
      ask('villaLevels','كم دورًا تريد للفيلا؟','احسب الدور الأرضي ضمن الإجمالي.',
        [['دور واحد','1'],['دوران','2'],['ثلاثة أدوار','3']],{count:true});
    if(!/نوم|غرف(?:تين|تان)|غرف(?![\p{L}])|اجنحة|جناح|ماستر|bedroom/iu.test(t))
      ask('villaBedrooms','كم غرفة نوم تحتاج؟','اختر العدد الإجمالي في الفيلا، بما فيها الغرفة الرئيسية.',
        [['٣ غرف نوم','3'],['٤ غرف نوم','4'],['٥ غرف نوم','5']],{count:true});
  }
  // «الملحق لا ياخذ مساحة»، «ملحق ومسبح⏎غير مطلوب⏎حديقة»: where a refusal stands beside it, its place is not asked
  const refusedBeside=p=>/(?:^|\s)[وف]?(?:لا|ما|مو|موب|مب|مش|غير|ليس|بدون|ماله)(?=\s|$)/u.test(norm(p.quote))||/^[^\S\n]*[:،,\-–]?[^\S\n]*(?:لا|ما|مو|موب|مب|مش|غير|ليس|ماله)(?=\s|$)/u.test(norm(original.slice(p.end)))||/^[^\n]*\n\s*(?:لا|ما|مو|موب|مب|مش|غير|ليس|ماله)(?=\s|$)[^\n:]*(?:\n|$)/u.test(norm(original.slice(p.end)).replace(/^[^\n]*$/,''));
  if(has('annex')&&!said.parts.some(p=>p.ids.includes('annex')&&(p.negated||refusedBeside(p)))&&!/ملحق\S*(?:\s+\S+){0,2}\s+\S*(?:علوي|سطح|خارجي|منفصل|حوش|ارضي|فوق|تحت|سفلي|جنب|خلف|امام)|(?:سطح|حوش|فوق)\S*\s+(?:\S+\s+)?ملحق|روف/.test(t))
    ask('annexPlace','أين تريد الملحق؟','يحسب ضمن الأدوار إذا كان فوق السطح، ويأخذ من الحوش إذا كان منفصلًا.',
      [['فوق السطح','الملحق فوق السطح'],['في الحوش','الملحق مبنى منفصل في الحوش']]);
  if(villa&&!has('majlis')&&!/مجلس|ديواني|majlis/i.test(t))
    ask('majlis','هل تريد مجلسًا للضيوف؟','يحدد مدخل الضيوف وفصلهم عن العائلة.',
      [['مجلس رجال','مجلس رجال'],['مجلس رجال ومجلس نساء','مجلس رجال ومجلس نساء'],['بدون مجلس','بدون مجلس']]);
  const guests=/مقلط|(?:طعام|سفرة).{0,18}(?:ضيوف|رجال|مشترك|مجلس)/.test(t);
  const family=/(?:طعام|سفرة).{0,18}(?:عائل|اسر)/.test(t);
  const majlis=/مجلس/.test(t) && !/(?:بدون|لا اريد|دون|بلا|ما ابغى|ما ابي|لا احتاج) (?:ال)?(?:مجلس|سفرة|غرفة طعام|صالة طعام)/.test(t);
  if(majlis && /سفرة|غرفة (ال)?طعام|صالة (ال)?طعام/.test(t) && !guests && !family)
    ask('dining','من يستخدم غرفة الطعام؟','يحدد موقعها بالنسبة للضيوف والأسرة.',
      [['الضيوف','غرفة الطعام للضيوف'],['العائلة فقط','غرفة الطعام للعائلة فقط'],['مشتركة','غرفة الطعام مشتركة']]);
  const route=t.match(/(?:(?:ما ابي|ما ابغى|بدون|دون|لا اريد|بلا|لا) )?باب مباشر|ممر (?:ضيوف )?خاص/gu);
  if(route)facts.push(...route);
  if(majlis && (guests||/للضيوف|مشتركة/.test(answers.get('dining')||'')) && !route && !/متصل|مباشرة|ممر/.test(t))
    ask('route','كيف يصل الضيف من المجلس للمقلط؟','الباب يحتاج جدارًا مشتركًا. الممر يحتاج مساحة مستقلة.',
      [['باب مباشر','باب مباشر بين المجلس وغرفة الطعام'],['ممر ضيوف خاص','ممر ضيوف خاص بين المجلس وغرفة الطعام بدون باب مباشر']]);
  if(/مستودع|مخزن/.test(t)&&/استلام/.test(t)&&/شحن|تحميل/.test(t)&&!/(?:شحن|استلام).{0,35}(?:منفصل|مشترك|متقابل|نفس الجهة|جهة واحدة|شمال|جنوب|شرق|غرب)/.test(t))
    ask('docks','كيف توزّع الاستلام والشحن؟','يحدد مواقع الأرصفة وحركة الشاحنات.',
      [['مشتركان','ساحة مشتركة للاستلام والشحن'],['منفصلان على جهة واحدة','استلام وشحن منفصلان على جهة واحدة'],['جهتان متقابلتان','ساحتان متقابلتان للاستلام والشحن']]);
  const fleet=/(?:مستودع|مخزن|warehouse)/i.test(t)&&/(?:رافعات|forklifts\b)/i.test(t);
  const equipment=t.replace(/(?:ممر(?:ات)?|مسار(?:ات)?|شحن|حرك[ةه]|مواقف)\s+(?:ال|لل)?رافعات|forklifts?\s+(?:parking|lanes?|aisles?|charging)/gi,'');
  if(fleet&&/رافعات|forklifts\b/i.test(equipment)&&
    !/(?:بدون|بلا|دون|ما ابي|لا اريد|without|no)\s+(?:ال)?(?:رافعات|forklifts)|(?:\d+|ثلاث[ة]?|اربع[ة]?|خمس[ة]?|ست[ة]?|سبع|ثماني|تسع|عشر)\s*(?:رافعات|forklifts)|عدد\s+(?:ال)?رافعات\s*[:=]?\s*\d+/i.test(equipment))
    ask('forklift','كم رافعة تحتاج داخل المستودع؟','يتغير موضع الوقوف ومساحة المناورة مع العدد. اكتب العدد المطلوب أو عدّل الوصف إن كنت تقصد الممر فقط.',
      [['رافعة واحدة','1'],['رافعتان','2'],['ثلاث رافعات','3']],{required:true,count:true});
  if(/مكاتب/.test(t)&&!/(?:بدون|بلا|دون|ما ابي|لا اريد) (?:ال)?مكاتب/.test(t)&&!/(?:\d+|ثلاث[ة]?|اربع[ة]?|خمس[ة]?|ست[ة]?|عدة مكاتب مفتوحة)\s*مكاتب|مكاتب\s*(?:مفتوح|عددها|\d)/.test(t))
    ask('offices','ذكرت مكاتب، كم مكتبًا تحتاج؟','اكتب العدد أو حدّد طريقة توزيع المساحة.',
      [['مساحة مفتوحة','مساحة عمل مفتوحة'],['بحسب الموظفين','اقترح عدد المكاتب بحسب عدد الموظفين']]);
  if(answers.has('offices')&&!/^\d+ مكاتب$/.test(asciiNumberText(answers.get('offices'))))
    warnings.push('المسودة السريعة تحتاج عدد المكاتب. اكتب عددًا محددًا أو تابع اختيار التوزيع مع المصمم.');
  const boundaryText=boundaryContext(t);
  const partial=partialBoundary.test(boundaryText)||partialBoundary.test(plain(answers.get('boundary')));
  const access=localAccessRequest(original);
  const open=!partial&&!access.wall&&(access.excludedWall||noBoundary.test(boundaryText));
  if(partial)warnings.push(partialNote);
  if(open && access.gate){
    warnings.push('طلبت حدودًا مفتوحة وذكرت بوابات. حدّد موضع البوابات المستقلة أو عدّل الوصف قبل الرسم السريع.');
  }
  if(open && !t.includes('بدون سور'))facts.push('بدون سور');
  const wall=access.wall;
  if(!open&&!wall&&plotted)
    ask('boundary','كيف تريد حدود الأرض؟','نقترح سورًا بارتفاع ٢٫٤ م للأرض المستقلة إذا سمحت المداخل. السور الجزئي يحتاج رسمًا منفصلًا.',
      [['سور وبوابات','أريد سورًا على حدود الأرض مع بوابات عند المداخل'],['بدون سور','أريد حدود الأرض مفتوحة بدون سور'],['سور جزئي','أريد سورًا جزئيًا']]);
  // A wall on some sides only is drawn by hand: its gates are not asked about here.
  if(!open && (wall || /^أريد سور/.test(answers.get('boundary')||'')) && !partialBoundary.test(plain(answers.get('boundary')))){
    if(!boundaryHeight.test(boundaryText))
      ask('height','كم ارتفاع السور؟','اكتب الارتفاع بالمتر وحدّد الأجزاء المختلفة إن وجدت.',[]);
    if(!/(?:بواب(?:[ةه]|تين|تان|ات)|مدخل)\s+(?:لل|ال|ل)?مشا[ةه]/.test(t))
      ask('people','كم بوابة للمشاة؟','تحدد مسارات الدخول سيرًا.',[['واحدة','بوابة مشاة واحدة'],['اثنتان','بوابتان للمشاة']]);
    if(!/(?:بواب(?:[ةه]|تين|تان|ات)|مدخل)\s+(?:لل|ال|ل)?(?:سيار|مركب)/.test(t))
      ask('cars','كم بوابة للسيارات؟','تحدد مداخل المواقف.',[['واحدة','بوابة سيارات واحدة'],['لا توجد','بدون بوابة سيارات']]);
  }
  // «القبو: لا / مصعد: نعم»: what the list below reads as a wish, or shows whole, is not also written as refused
  const wished=r=>r.metric==='stated_space_absent'&&(said.unread.some(q=>q.includes(r.evidence))||said.parts.some(p=>!p.negated&&p.start<r.source_span.end&&p.end>r.source_span.start&&norm(p.quote).replace(/(^| )ال/g,'$1').includes(norm(r.label).replace(/(^| )ال/g,'$1'))));
  // «بدون: قبو، مسبح، مجلس نساء»: nor what stands there already, part of it refused and part of it asked about
  const told=r=>{const its=norm(r.evidence.split(/[،,:/|()\n-]|\sو/u).pop().trim());
    return said.unread.some(q=>saysNo(q)&&norm(q).includes(its))||(said.parts.some(p=>p.negated&&p.start<r.source_span.end&&p.end>r.source_span.start)&&[...said.unread,...said.parts.map(p=>p.quote)].some(q=>norm(q).includes(its)));};
  for(const r of statedRooms(original))if(!facts.some(f=>f.includes(r.evidence))&&!wished(r)&&!told(r))facts.push(r.evidence);
  if(/ولا مرور بالصالة/.test(t))facts.push('ممنوع المرور بالصالة');
  if(/معرض|showroom/i.test(t) && /مستودع|warehouse/i.test(t) && /ورشة|workshop/i.test(t))
    warnings.push('ذكرت معرضًا وورشة ومستودعًا. التوليد السريع لا يضمن فصل هذه الأنشطة أو مسارات الزوار. احتفظ بالوصف للمراجعة أو عدّل نطاقه.');
  if(/مشغل خزف|ورشة خزف|pottery studio/i.test(t))
    warnings.push('مشغل الخزف خارج نطاق المولّد السريع. احتفظ بوصف الأنشطة للمراجعة، ولا تعتمد نموذجًا سكنيًا أو مستودعًا بديلًا.');
  for(const q of questions)if(children.boundary.includes(q.id))q.group='تفاصيل السور';
  questions.sort((a,b)=>Number(!!b.required)-Number(!!a.required)||ORDER.indexOf(a.id)-ORDER.indexOf(b.id));
  let stale=null, household;
  if(villa&&!repeated.size){
    const counts=stated('room_count').filter(c=>c.role==='bedroom');
    const fixed=splitBedroomTotal(t)??(counts.length===1?counts[0].expected:0);
    household=householdInterview(original,answers,fixed,questions.some(q=>q.id==='villaBedrooms'));
    const issue=household.review(household.saved).conflict;
    if(issue&&!conflict){conflict=issue;warnings.push(issue);}
  }
  for(const [id,answer] of answers){
    const q=questions.find(item=>item.id===id);
    // An edited brief may now say the same thing as an earlier answer.
    // A contrary figure, changed unit, or change of building type still blocks.
    if(!q&&id==='dimensionScope'&&landSaid){
      const given=landSides?landSides[1]*landSides[2]:Number(landSaid.match(/\d+(?:\.\d+)?/)?.[0]);
      if(lot&&(landTold.length!==1||Math.abs(landTold[0]-given)<=Math.max(0.5,given*0.01)))continue;
    }else if(!q&&id==='dimensionScope'&&!villa&&dims.some(d=>d.unit==='m'&&d.scope==='site'&&answer==='الأرض '+d.sides.join(' × ')+' م'))continue;
    else if(!q&&villa){
      if(id==='bedroomBasis'&&answer===householdBasis&&answers.has('villaBedrooms')&&answers.has('household'))continue;
      if(Object.hasOwn(householdNames,id)&&household?.superseded!==id)continue;
      if(id==='dimensionScope'&&dims.some(d=>d.unit==='m'&&d.scope!=='unknown'&&
         dims.filter(other=>other.scope===d.scope).length===1&&
         answer===(d.scope==='site'?'الأرض ':'المبنى ')+d.sides.join(' × ')+' م'))continue;
      if(id==='villaLevels'){
        const n=answer==='دور واحد'?1:answer==='دوران'?2:Number(asciiNumberText(answer).trim().split(/\s+/)[0]);
        const counts=stated('level_count');
        if(counts.length&&counts.every(c=>c.expected===n))continue;
      }
      if(id==='villaBedrooms'&&/^[1-9]\d{0,3} غرف(?:ة)? نوم$/.test(asciiNumberText(answer))){
        const n=Number(asciiNumberText(answer).trim().split(/\s+/)[0]);
        const counts=stated('room_count').filter(c=>c.role==='bedroom');
        const split=splitBedroomTotal(t);
        if(counts.every(c=>c.expected===n)&&(split===null?counts.length:split===n))continue;
      }
    }
    if(!q || (q.required&&!q.count&&!q.options.some(([,v])=>v===answer)) || (id==='frontage' && /^الضلع بطول /.test(answer) && !q.options.some(([,v])=>v===answer))){
      stale={id,label:names[id],answer};
      if(q){q.answer=undefined;q.selected=undefined;}
      conflict='تغيّر الوصف وبقي قرار سابق عن «'+names[id]+'». راجع السطر أو احذفه قبل المتابعة.';
      warnings.push(conflict);
      break;
    }
  }
  if(repeated.size){
    conflict='تكرر قرار «'+names[[...repeated][0]]+'». أبقِ إجابة واحدة في الوصف ثم تابع.';
    warnings.push(conflict);
  }
  if(stale)household=undefined;
  const dimensions=[];
  if(landSaid&&!landSides&&!conflict)dimensions.push('مساحة الأرض · '+landSaid.replace('الأرض ','')+'، أبعادها غير مكتملة.');
  if(statedArea>0&&!site&&!conflict)dimensions.push('مساحة الأرض · '+statedArea+' م²، أبعادها غير مكتملة.');
  const unitsConfirmed=questions.some(q=>q.id==='measureUnit'&&q.answer===q.options[0][1]);
  for(const [i,d] of scoped.entries()){
    const measured=d.unit||unitsConfirmed&&(d===footprint||d===site);
    if(d.scope==='unknown'||!measured||conflict)continue;
    const size=area(d);
    if(!Number.isFinite(size)||size<.01)continue;
    const label=d.scope==='site'?'مساحة الأرض':'مساحة مستطيل المبنى';
    const line=label+' · '+d.sides.join(' × ')+' م = '+round(size)+' م²';
    dimensions.push(line);
    if(dims[i].scope==='unknown'||single||!d.unit){
      const old=facts.findIndex(item=>item.includes(' · '+dims[i].quote));
      if(old!==-1)facts[old]=line;
    }
  }
  const decisions=conflict?[]:[...answers].map(([id,v])=>{
    if(id!=='scope')return names[id]+' — '+v;
    const perLevel=flatScopeOptions[1][1]===v;
    if(!perLevel)return 'إجمالي الشقق في المبنى — '+n;
    const total=Number.isInteger(floors)&&floors>0?'، الإجمالي المتوقع '+(n*floors)+' إذا كانت جميع الأدوار سكنية':'';
    return 'عدد الشقق في كل دور — '+n+total;
  });
  return {original,villa,household,questions,conflict,stale,facts:understood(facts,said.parts),unread:said.unread,guesses:said.guesses,ideas:[...answers.keys()].some(id=>!['dimensionScope','streetSide','frontage'].includes(id))?[]:ideas(original,said),warnings,dimensions,decisions,conditions:[...new Set(conditions)],partial};
}


// Buildings that stand on their own land, so the land, its street and its fence are worth asking about.
const STANDS_ALONE=/(?:فيلا|فيللا|فله|فلة|بيت|منزل مستقل|مستودع|عمارة|بناي[ةه]|استراحة|شاليه|دبلكس|دوبلكس|مدرسة|مسجد|قاعة مناسبات|فندق|فرع بنك|معرض سيارات|ورشة (?:صيانة|سيارات)|مبنى مكاتب|مطعم|مصنع)/;

// What changes the design most is asked first; a question that an answer brings («أي ضلع على الشارع؟»)
// comes after it, so that going on never steps over it.
const ORDER=['clash','measureUnit','dimensionScope','scope','streetSide','frontage','villaLevels','villaBedrooms','annexPlace','majlis',
  'dining','route','docks','offices','forklift','boundary','height','people','cars'];

/* What the page lists as understood: every part of the description in his words, in the order that
   matters for the design, and beside each the value a rule read where it says more than his words do
   (metres, an area, a proposed meaning). */
function understood(facts,parts){
  const words=s=>norm(s).replace(/[«»()·:،,؛;×*؟?]/g,' ').split(/\s+/).map(w=>w.replace(/^و(?=\p{L}{2})/u,'')).filter(w=>w&&w!=='في'&&w!=='و');
  const digits=s=>norm(s).match(/\d+(?:\.\d+)?/g)||[];
  const rows=[], byRow=new Map();
  for(const p of parts){
    const label=p.label+(p.where?' ('+p.where+')':''), name=norm(p.name).replace(/^ال/,'');
    // «بلا قبو ولا قبو»: one refusal said twice is one line
    const said=p.negated&&norm(p.quote).endsWith(name), key=label+(p.negated?'|'+(said?name:p.start):'');
    let row=byRow.get(key);
    if(row&&said)continue;
    if(!row){row={label,quotes:[],values:[]};byRow.set(key,row);rows.push(row);}
    // «المسبح والقبو غير مطلوبين»: the first name says nothing of it by itself, and would read as a wish
    row.quotes.push(p.negated&&!saysNo(p.quote)?p.quote+' (غير مطلوب)':p.quote);
  }
  const first=[], text=row=>row.label+' · '+row.quotes.join('، ');
  for(const row of rows)row.words=new Set(words(text(row)));
  for(const fact of new Set(facts)){
    const value=words(fact.includes(' · ')?fact.slice(fact.indexOf(' · ')+3):fact);
    const share=row=>value.filter(w=>row.words.has(w)).length;
    // its row: the one that shares most of its words, the name it was given counting too («مقاس مجلس رجال»)
    const near=row=>share(row)*2+words(fact).filter(w=>row.words.has(w)).length;
    const best=rows.reduce((a,b)=>!a||near(b)>near(a)?b:a,null);
    if(best&&share(best)===value.length)continue;
    const n=best?digits(best.quotes.join(' ')):[];
    // the same measure, read: «20 × 25 م = 500 م²» stands in place of «أرض 20 في 25»
    if(best&&n.length&&best.quotes.length===1&&n.every(d=>digits(fact).includes(d))&&words(best.quotes[0]).length<=n.length+2)best.read=fact;
    // the same words, with the note that he gave no unit
    else if(best&&best.quotes.length===1&&fact.endsWith(' (الوحدة غير مذكورة)')&&words(best.quotes[0]).join(' ')===words(fact.slice(fact.indexOf(' · ')+3,fact.lastIndexOf(' ('))).join(' '))best.read=fact;
    else if(best&&share(best)>0)best.values.push(fact);
    else first.push(fact);
  }
  return [...new Set([...first,...rows.flatMap(row=>[row.read||text(row),...row.values])])];
}

// «عندي أرض وما أدري وش أبني عليها»، «أبي بيت حلو»: he has not said yet what he wants. Three starts to
// press, each written under his own words in full; nothing is added before he presses. The same when nothing he
// wrote was understood («وش تقترح لي؟»): no description ends without a next step (owner, 29 Dec 2026).
const HOME_IDEAS=[
  ['فيلا عائلية من دورين','فيلا من دورين، ٤ غرف نوم ومجلس رجال ومقلط وصالة ومطبخ، وغرفة خادمة.'],
  ['بيت دور واحد','فيلا دور واحد، ٣ غرف نوم ومجلس وصالة ومطبخ وحوش.'],
  ['فيلا دورين وشقة','فيلا من دورين فيها شقة مستقلة بمدخلها، ٤ غرف نوم للعائلة ومجلس رجال وصالة ومطبخ.'],
];
const LAND_IDEAS=[
  ['فيلا لعائلتي',HOME_IDEAS[0][1]],
  ['عمارة للإيجار','عمارة سكنية للإيجار من ثلاثة أدوار، شقتان في كل دور، وفي كل شقة ٣ غرف نوم وصالة ومطبخ وحمامان.'],
  ['محلات وفوقها سكن','مبنى فيه محلات في الدور الأرضي وفوقها دوران سكنيان، شقتان في كل دور.'],
];
function ideas(text,{parts}){
  const open=parts.every(p=>['type','style','city','rent','people'].includes(p.ids[0])||(p.ids[0]==='land'&&!/\d/.test(plain(p.quote))));
  if(!open||!text.trim()||text.trim().length>160)return [];
  const type=parts.find(p=>p.ids[0]==='type');
  if(type&&!/بيت|منزل|فيلا|فيللا|فله|فلة|سكن/.test(plain(type.quote)))return [];
  return type?HOME_IDEAS:LAND_IDEAS;
}

/* Two things in one description that cannot both hold: one question, each answer the description
   without the other one, and «كلاهما صحيح» when his words do hold together. Nothing is chosen for him.
   Not asked where the words themselves tell the two apart: later, in another place, another man's house,
   the reason for the refusal. */
const KEEP='كلاهما صحيح';
const APART=/(?:^|\s)[وفبل]?(?:بعدين|لاحقا|(?:ال)?مستقبل\S*|سنه|سنتين|سنوات|(?:ال)?مرحله|اذا|لو|برا|خارج|فقط|للسطح|عند|يكون (?:في|ب|علي|فوق|تحت)|خطر|يكلف|تكلف|غالي|مكلف|ازعاج|بضايع|شحن|يحتاج (?:صيان|تنظيف|عنايه|متابعه)\S*)(?=\s|$)/u;
// «بدون مسبح لان المسبح يتعب» gives the reason of the refusal; «مع مصعد لان امي كبيرة» that of the wish.
const REASON=/(?:^|\s)[وفبل]?(?:بس|لان\S*|عشان|علشان|بسبب|مثل\S*|زي)(?=\s|$)/u;
const REFUSED_AFTER=/^\s+(?:ما|مو|مب|موب|لا|مش)\s?(?:[نا]?(?:بيه?ا?|بغي?ه?ا?)|نحتاج|احتاج|نحتاجه|احتاجه|[نا]ريده?|لازم|ضروري|مطلوب|له داعي)$/u;
const OTHERS=/(?:^|\s)[وفبل]?(?:(?:ال)?(?:قديم|سابق|حالي)\S*|كان|كانت|جاري|جارنا|جنبي|جنبنا|المجاور\S*|جارتي|جيران\S*|اخوي|اختي|صديق\S*|عمي|نسيبي|عندهم)(?=\s|$)/u;
const dash=(text,i)=>text[i]==='-'&&/\s/.test(text[i+1]||' ')&&/\s/.test(text[i-1]||' ');
const splits=(text,i)=>/[،,؛;\n!?؟]/.test(text[i])||text[i]==='.'&&!/\d/.test(text[i+1]||'')||dash(text,i);
function around(text,a,b,stops=splits){
  while(a>0&&!stops(text,a-1))a--;
  while(b<text.length&&!stops(text,b))b++;
  return [a,b];
}
// The description without the words from ``a`` to ``b``: the clause goes with them when nothing else is in it,
// and so does the word that brought them («مع مصعد»، «وأبي مسبح»).
function cut(text,a,b){
  if(text[a-1]==='و'&&!/\p{L}/u.test(text[a-2]||' '))a--;
  const [from,to]=around(text,a,b);
  if(blank(text.slice(from,a))&&blank(text.slice(b,to)))[a,b]=[from,to];
  else if(a>from&&blank(text.slice(from,a))&&!/^\s+و/.test(text.slice(b,to)))a=from;
  else{
    const more=!blank(text.slice(b,to)), lead=()=>{let i=a;while(i>from&&/\s/.test(text[i-1]))i--;let j=i;while(j>from&&!/\s/.test(text[j-1]))j--;return [j,i];};
    let [i,j]=lead();
    const next=/^\s+و(?=(\p{L}{3}\S*|\p{N}))/u.exec(text.slice(b,to)), and=next&&(/^\p{N}/u.test(next[1])||opensWithAnd('و'+next[1]))?next:null;
    // «مع قبو على أرض ٢٥ × ٣٠» → «على أرض ٢٥ × ٣٠»: it brought the thing, not what stands after it
    if(more&&!and&&/^\s/u.test(text.slice(b,to)))for(;i<j&&/^(?:و?(?:مع|معها?|فيها?|بها?|عندي|عندنا)|و)$/u.test(text.slice(i,j));[i,j]=lead())a=i;
    // «مع مصعد وصالة كبيرة» → «مع صالة كبيرة»؛ «فيها قبو وفيها مجلس» → «فيها مجلس»
    else if(more&&and&&i<j&&blank(text.slice(i,j))&&!/^و$/.test(text.slice(i,j))){if(/^(?:فيها?|معها?|مع|بها?)\s/u.test(text.slice(b+and[0].length)))a=i;b+=and[0].length;}
    else if(!more)for(;i<j&&blank(text.slice(i,j));[i,j]=lead())a=i;
  }
  let l=a,r=b;
  while(l>0&&/[ \t]/.test(text[l-1]))l--;
  while(r<text.length&&/[ \t]/.test(text[r]))r++;
  const mark=c=>/[،,؛;.-]/.test(c||''), ends=c=>c===undefined||c==='\n';
  if(mark(text[r])&&(mark(text[l-1])||ends(text[l-1]))){r++;while(/[ \t]/.test(text[r]||''))r++;}
  while(l>0&&ends(text[r])&&(mark(text[l-1])||/[ \t]/.test(text[l-1])))l--;
  if(ends(text[l-1])&&text[r]==='\n')r++;
  const left=text.slice(0,l), right=text.slice(r);
  return (left+(!left||!right||/\n$/.test(left)||/^[\n،,؛;.!?؟]/.test(right)?'':' ')+right).trim();
}
function clashes(text,parts,analysis,settled=new Set()){
  const bare=s=>norm(s).replace(/^[وفب]?(?:ال|لل)/,''), out=[];
  const sorted=[...parts].sort((x,y)=>x.start-y.start), sentence=(t,i)=>/[\n!?؟]/.test(t[i])||t[i]==='.'&&!/\d/.test(t[i+1]||'');
  // his words about one part: from the part before it in the clause to the one after it
  const about=o=>{
    const [from,to]=around(text,o.start,o.end);
    const before=sorted.filter(x=>x!==o&&x.end<=o.start&&x.end>from).pop(), after=sorted.find(x=>x!==o&&x.start>=o.end&&x.start<to);
    return norm(text.slice(before?.end??from,after?.start??to));
  };
  const apart=o=>APART.test(about(o))||REASON.test(norm(text.slice(around(text,o.start,o.end)[0],o.start)));
  const others=o=>OTHERS.test(norm(text.slice(around(text,o.start,o.end,sentence)[0],o.end)));
  const add=q=>{if(!out.length&&!settled.has(q.label))out.push({keep:KEEP,...q});};
  for(const p of parts){
    // «أو ظهرت غرفة نوم بلا نافذة»: a window, a door or a finish is one room's, so two sentences about it hold together
    if(!p.negated||['type','city','windows','entrance','privacy','finish','style','height','size'].includes(p.ids[0]))continue;
    const end=p.again??p.end, ruled=text.slice(p.start,end).trim().replace(/^و(?=بدون|بلا|لا|ما)/,'');
    // «بدون مسبح خارجي» rules out one kind only, «بدون درج في الصالة» one place
    // «المسبح ما نبيه» rules it out as «بدون مسبح» does
    const after=norm(ruled).startsWith(norm(p.name))&&REFUSED_AFTER.test(norm(ruled).slice(p.name.length));
    if(bare(ruled).split(' ').length>4||!(norm(ruled).endsWith(norm(p.name))||after)||others(p))continue;
    // «المجلس بدون حمام»: one room without it, not the whole house
    // «غرفة الخادمة: بدون حمام»: that room without it; a lift or a basement is the house's
    const field=/([^\n:=،,؛;.|/•\t]+)[:=][^\S\n]*$/u.exec(text.slice(0,p.start))?.[1].trim().split(/\s+/)??[];
    if(/^(?:بدون|بلا|دون|من\s+(?:غير|دون))\s/u.test(norm(ruled))&&!['lift','pool','basement','annex','yard','fence','levels'].includes(p.ids[0])&&[4,3,2,1].some(n=>{const name=field.slice(-n).join(' '), of=field.length>=n?saidParts(name).parts:[];
      return of.length===1&&of[0].start===0&&of[0].end===name.length&&!of[0].negated&&of[0].ids[0]!==p.ids[0]&&!['type','levels','city','style','land','area','street','roof','yard'].includes(of[0].ids[0]);}))continue;
    const before=sortedParts(text.slice(around(text,p.start,p.start)[0],p.start)).parts.pop();
    if(before&&!before.negated&&(/^ال/.test(before.name)||['bath','kitchen','dining','living','store'].includes(p.ids[0]))&&before.quote===before.name&&!['type','levels','city','style','land'].includes(before.ids[0])&&text.slice(0,p.start).trim().endsWith(before.name))continue;
    // «مو ١٦ بكل دور» corrects a number; «ثلاثة أدوار بدون الملحق» counts without it
    // «الأرضي بدون مطبخ والمطبخ فوق»: one storey without it
    if(!['lift','pool','basement','annex','yard','fence'].includes(p.ids[0])&&/(?:^|\s)(?:(?:ال)?(?:دور|طابق|ملحق|سطح|قبو)(?:\s+\S+)?|ال(?:ارضي|اول|ثاني|ثالث|علوي))\s*$/u.test(norm(text.slice(around(text,p.start,p.start)[0],p.start))))continue;
    if(/\d/.test(plain(ruled))||/^ال/.test(p.name)&&sorted.some(x=>x.ids[0]==='levels'&&x.end<=p.start&&!text.slice(x.end,p.start).trim()))continue;
    if(/^\s+(?:في|داخل|عند|علي|تحت|فوق|بين|ب(?=ال))/u.test(norm(text.slice(end,end+12))))continue;
    const same=p.again?[{start:p.again,end:p.end,name:p.name,named:p.againNamed}]:parts.filter(o=>o!==p&&!o.negated&&o.where===p.where&&o.ids[0]===p.ids[0]&&(bare(o.name)===bare(p.name)||norm(o.name)==='ب'+bare(p.name)));
    const other=same.find(o=>!apart(o)&&!others(o));
    if(!other)continue;
    // what he wrote of the thing itself goes with it: «مسبح (٤×٨)»، «قبو فيه سينما»; the reason and what comes after stay
    const its=ownWords(text,other.named??other.end);
    const noun=p.name.replace(/^ال/,''), wanted=text.slice(other.start,its).trim().replace(other.name.startsWith('و')?/^$/:/^و/,'');
    add({label:'كتبت «'+ruled+'» و«'+wanted+'». أيهما تريد؟',why:'لا نخمّن عنك. نحذف الآخر من وصفك، وتقدر تعدّله بعدها.',
      options:[['مع '+noun,cut(text,p.start,end)],['بدون '+noun,cut(text,other.start,its)]]});
  }
  const levels=analysis.candidates.filter(c=>c.metric==='level_count');
  const one=levels.length===1&&levels[0].expected===1?levels[0].evidence:null;
  const upper=/(?:درج|سلم)(?:\s+داخلي)?\s+(?:(?:إلى|الى)\s+ال|لل)(?:دور|طابق)\s+(?:ال)?(?:ثاني|علوي)/u.exec(text);
  const rise=upper&&{start:upper.index,end:upper.index+upper[0].length};
  if(one&&rise&&text.includes(one)&&!apart(rise)&&!others(rise))
    add({label:'كتبت «'+one+'» و«'+upper[0]+'». كم دورًا تريد؟',why:'الدرج للدور الثاني يعني دورين. نصحّح وصفك حسب اختيارك.',
      options:[['دوران',text.replace(one,/طابق/.test(one)?'طابقين':'دورين')],['دور واحد بدون درج',cut(text,rise.start,rise.end)]]});
  // «فيلا دورين، ٣ أدوار»: two totals for one building, with nothing between them that the second could belong to
  const totals=sorted.filter(p=>p.ids[0]==='levels'&&!p.negated&&!p.where).map(p=>{
    const q=plain(p.quote), m=q.match(/^(?:و|من )*(?:(دورين|دوران|طابقين|طابقان)|(?:دور|طابق) (واحد)|(\d+) (?:ادوار|دور|طوابق|طابق))$/);
    return m&&{...p,n:m[1]?2:m[2]?1:Number(m[3])};
  }).filter(Boolean);
  const [first,second]=totals;
  if(totals.length===2&&first.n!==second.n&&!parts.some(p=>['annex','basement','roof'].includes(p.ids[0]))&&parts.filter(p=>p.ids[0]==='type').length<2&&
    !sorted.some(p=>p.start>=around(text,second.start,second.end)[0]&&p.start>=first.end&&p.end<=second.start)&&!/(?:^|\s)(?:او|لا|بل|يعني|اقصد|خل\S*)(?=\s|$)/.test(norm(text.slice(first.end,second.end)))&&
    !apart(second)&&!others(second)&&!others(first)&&![first,second].some(p=>/^\s+(?:ل|فيها?|منها?|(?:ال)?(?:سكن|تجاري|مكاتب|محلات|معارض|مواقف|شقق|تاجير|ايجار)|ل?كل |وال(?:دور|طابق|ارضي))/.test(norm(text.slice(p.end,p.end+24))))&&
    !/(?:^|\s)(?:ال)?(?:مجمع|كومباوند|مباني|مبنيين|عمارتين|فلتين|فيلتين)(?!\p{L})/u.test(norm(text)))
    add({label:'كتبت «'+first.quote+'» و«'+second.quote+'». كم دورًا تريد؟',why:'عدد الأدوار يغيّر التصميم كله. نحذف الآخر من وصفك.',
      options:[[first.quote,cut(text,second.start,second.end)],[second.quote,cut(text,first.start,first.end)]]});
  const small=/(?:^|\s)(?:ال)?(?:بيت|منزل|فيلا|فله|فلة|شاليه|استراحة|شقة) (صغير[ةه]?(?: (?:جدا|جدًا|مره|مرة))?)/u.exec(text);
  const metres=small&&/مساح\S* (?:البناء |المبنى )?(\d[\d.,]*) ?(?:متر|م)/u.exec(asciiNumberText(text));
  // a small house on a big plot is no contradiction
  if(metres&&Number(metres[1].replace(/,/g,''))>=1500&&!/(?:ارض|قطعه)\S*(?:\s+\S+){0,3}\s*$/.test(norm(text.slice(0,metres.index))))
    add({keep:'نعم، المساحة صحيحة',label:'كتبت «'+small[1]+'» والمساحة '+metres[1]+' متر. هل المساحة صحيحة؟',why:'المساحة تغيّر التصميم كله.',options:[],fix:'أصحّح المساحة في الوصف'});
  return out;
}

// A plain-language preview of the server's brief. Never append examples, derived
// areas or role instructions to the client's text or persist them as requirements.
export function designOutline({original,villa,questions,conflict,dimensions,decisions,conditions=[],partial=false}) {
  const required=questions.filter(q=>q.required&&!q.answer).map(q=>q.label);
  const pending=conflict?[conflict]:required;
  const constraints=[...dimensions,...decisions.filter(v=>!v.startsWith('نطاق القياس')||!dimensions.length),...conditions];
  if(partial)constraints.push(partialNote);
  if(dimensions.some(v=>v.startsWith('مساحة الأرض'))&&!dimensions.some(v=>v.startsWith('مساحة مستطيل المبنى')))
    constraints.push('مسطح البناء غير محدّد بهذا القياس.');
  if(dimensions.some(v=>v.startsWith('مساحة مستطيل المبنى'))&&!dimensions.some(v=>v.startsWith('مساحة الأرض')))
    constraints.push('مساحة الأرض غير محدّدة بهذا القياس.');
  return [
    ['المهمة',pending.length?'استكمال المعلومات قبل إنشاء التصميم المبدئي.':villa?'إعداد تصميم مبدئي لفيلا وفق وصفك وقراراتك.':'إعداد تصميم مبدئي وفق وصفك وقراراتك.'],
    ['السياق',original.trim()],
    ['الدور','مصمّم معماري يراعي توزيع الفراغات والحركة والخصوصية.'],
    ['الشروط والقيود',[...constraints,...pending,'الحفاظ على الأعداد وما استبعدته. توضيح أي افتراض إضافي.'].join('\n')],
    ['شكل النتيجة','مخطط ومجسّم من النسخة نفسها، مع توضيح ما تعذّر تنفيذه.'],
    ['أمثلة للتوضيح فقط','عبارة «في كل دور» تعني أن العدد يتكرر، و«بدون» تستبعد العنصر. لا تُضاف أمثلة إلى طلبك.']
  ];
}
