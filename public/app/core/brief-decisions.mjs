// Locally derived questions only. The plain answer lines travel with the existing
// brief through sign-in, draft recovery and both generators. Never infer compliance.
import {asciiNumberText, analyzeBrief, dimensionMentions, requirementLabel, statedRooms} from './brief-program.mjs';

const names = {
  frontage:'ضلع الشارع', scope:'نطاق الشقق', dining:'استخدام غرفة الطعام',
  route:'طريق الضيوف', boundary:'حدود الأرض', height:'ارتفاع السور',
  people:'بوابات المشاة', cars:'بوابات السيارات', docks:'الاستلام والشحن', offices:'توزيع المكاتب'
};
const prefix = id => names[id] + ': ';
const plain = s => asciiNumberText(s).replace(/[ً-ْـ]/g,'').replace(/[أإآ]/g,'ا');
const children = {boundary:['height','people','cars'], dining:['route']};

// Only replace the line identified by the question. Repeated or manually
// conflicting statements stay visible for the owner to resolve.
export function splitDecisions(text) {
  const lines = text.split('\n'), answers = new Map();
  while (lines.length > 1) {
    const line = lines.at(-1);
    const id = Object.keys(names).find(k => line.startsWith(prefix(k)));
    if (!id || answers.has(id) || !line.endsWith('.')) break;
    answers.set(id,line.slice(prefix(id).length,-1));
    lines.pop();
  }
  return {original:lines.join('\n'),answers:new Map([...answers].reverse())};
}

export function decide(text,id,value) {
  if (!Object.hasOwn(names,id)) throw new Error('سؤال غير معروف.');
  const {original,answers} = splitDecisions(text);
  if (answers.get(id) !== value) for (const child of children[id] || []) answers.delete(child);
  if (value) answers.set(id,value.replace(/[\r\n]+/g,' ').trim());
  else answers.delete(id);
  return [original,...[...answers].map(([k,v]) => prefix(k)+v+'.')].join('\n');
}

export function reviewBrief(text,{units,levels}={}) {
  const {original,answers} = splitDecisions(text);
  const t=plain(original), questions=[], facts=[], warnings=[];
  const ask=(id,label,why,options,extra={})=>{
    questions.push({id,label,why,options,answer:answers.get(id),...extra});
  };
  const analysis=analyzeBrief(original);
  // Preserve the owner's constraint, with its negation. A quote isn't a measurement.
  for(const clause of original.split(/[،,؛\n]/u)) {
    if(/بواب|موقف|سور|صاف.{0,6}[٠-٩0-9]+\s*م|شحن|استلام|رافعات|ساحة|مشغل|مسبح|أضف مجلس|أضف.*مجلس|بدون مجلس/.test(clause) && clause.trim().length<=160)
      facts.push('«'+clause.trim()+'»');
  }
  const dims=dimensionMentions(original);
  for(const dim of dims) {
    const name={site:'الأرض',building:'المبنى',unknown:'قياس يحتاج تحديد الأرض أو المبنى'}[dim.scope];
    facts.push(name+' · '+dim.quote+(dim.unit?'':' (الوحدة غير مذكورة)'));
  }
  for(const c of analysis.candidates) {
    if (dims.some(d=>d.quote===c.evidence)) continue;
    facts.push(requirementLabel(c)+' · '+(c.shown || c.evidence)+(c.source==='inferred'?' (تفسير مقترح)':''));
  }
  const footprint=dims.find(d=>d.scope==='building');
  const site=dims.find(d=>d.scope==='site');
  let conflict='';
  if(footprint && site && Boolean(footprint.unit)===Boolean(site.unit)){
    const area=pair=>pair.sides[0]*pair.sides[1];
    const round=n=>Number(n.toFixed(3));
    const diff=area(footprint)-area(site);
    if(diff>0.000001){
      const unit=site.unit?' م²':' وحدة مربعة';
      conflict=(site.unit?'':'إذا كانت القياسات بالوحدة نفسها، ')+'مساحة الأرض '+round(area(site))+unit+
        ' ومساحة المبنى على الأرض '+round(area(footprint))+unit+'. الزيادة '+round(diff)+unit+
        ' قبل الارتدادات. عدّل القياسات أو وضّح الوحدة في الوصف. لن نقلّص المبنى تلقائيًا.';
      warnings.push(conflict);
    }
  }
  const street=t.match(/(?:ال)?شارع\s*(?:من\s*)?(?:ال)?(شرق|غرب|شمال|جنوب)/);
  const plot=dims.find(d=>d.scope==='site') || dims.find(d=>d.scope==='unknown');
  if(street && plot && plot.sides[0]!==plot.sides[1] && !/ضلع.{0,16}شارع|واجه[هة].{0,10}\d|شارع.{0,12}ضلع/.test(t)){
    ask('frontage','أي ضلع على الشارع ال'+street[1]+'ي؟','يحدد موقع المدخل واتجاه الواجهة. اختر الطول بالمتر.',
      plot.sides.map(s=>[s+' م','الضلع بطول '+s+' م على الشارع ال'+street[1]+'ي']));
  }
  const flats=[...t.matchAll(/(\d+)\s*(?:شقق|شقة|apartments?\b)/gi)];
  const n=Number(flats[0]?.[1]);
  const floors=Number(analysis.candidates.find(c=>c.metric==='level_count')?.expected || levels);
  if(flats.length===1 && Number.isSafeInteger(n) && n>0 && (Number(units)!==n || answers.has('scope')) &&
     !/(?:لكل|في كل|بكل|بالدور|لكل من|اجمال|مجموع|كامل المبنى|لكامل|الدور الواحد|شقق في الدور|per floor|total)/i.test(t)){
    ask('scope',n+' شقق للمبنى كله أو لكل دور؟','العدد يغيّر توزيع المساحة والمداخل.',
      [['المبنى كله','عدد الشقق المذكور إجمالي لكامل المبنى','total'],
       ['كل دور','عدد الشقق المذكور لكل دور','per_level']],{n,floors,required:true});
  }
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
  if(/مكاتب/.test(t)&&!/(?:\d+|ثلاث[ة]?|اربع[ة]?|خمس[ة]?|ست[ة]?|عدة مكاتب مفتوحة)\s*مكاتب|مكاتب\s*(?:مفتوح|عددها|\d)/.test(t))
    ask('offices','ذكرت مكاتب، كم مكتبًا تحتاج؟','اكتب العدد أو حدّد طريقة توزيع المساحة.',
      [['مساحة مفتوحة','مساحة عمل مفتوحة'],['بحسب الموظفين','اقترح عدد المكاتب بحسب عدد الموظفين']]);
  const open=/(?:بدون|بلا|دون|ما ابي|ما ابغى|لا اريد) (?:ال)?سور|ارض مفتوحة|دون احاطة/.test(t);
  if(open && !t.includes('بدون سور'))facts.push('بدون سور');
  const wall=/سور|اسوار|سياج|محاط بجدار/.test(t);
  if(!open&&!wall&&/(?:فيلا|فيللا|فله|فلة|بيت|منزل مستقل|مستودع|عمارة)/.test(t)&&
    !/(?:شقة داخل|داخل عمارة|داخل فيلا|مستودع صغير داخل)/.test(t))
    ask('boundary','كيف تريد حدود الأرض؟','يؤثر السور في الوصول من الشارع.',
      [['سور وبوابات','أريد سورًا على حدود الأرض مع بوابات عند المداخل'],['بدون سور','أريد حدود الأرض مفتوحة بدون سور'],['سور جزئي','أريد سورًا جزئيًا']]);
  if(!open && (wall || /^أريد سور/.test(answers.get('boundary')||''))){
    if(!/سور.{0,15}\d|ارتفاع.{0,5}\d.{0,8}سور/.test(t))
      ask('height','كم ارتفاع السور؟','اكتب الارتفاع بالمتر وحدّد الأجزاء المختلفة إن وجدت.',[]);
    if(!/بواب.{0,15}مشاة|مدخل (?:ال)?مشاة/.test(t))
      ask('people','كم بوابة للمشاة؟','تحدد مسارات الدخول سيرًا.',[['واحدة','بوابة مشاة واحدة'],['اثنتان','بوابتان للمشاة']]);
    if(!/بواب.{0,15}(?:سيار|مركب)|مدخل (?:ال)?سيار/.test(t))
      ask('cars','كم بوابة للسيارات؟','تحدد مداخل المواقف.',[['واحدة','بوابة سيارات واحدة'],['لا توجد','بدون بوابة سيارات']]);
  }
  for(const r of statedRooms(original))if(!facts.some(f=>f.includes(r.evidence)))facts.push(r.evidence);
  if(/ولا مرور بالصالة/.test(t))facts.push('ممنوع المرور بالصالة');
  if(/معرض|showroom/i.test(t) && /مستودع|warehouse/i.test(t) && /ورشة|workshop/i.test(t))
    warnings.push('ذكرت معرضًا وورشة ومستودعًا. التوليد السريع لا يضمن فصل هذه الأنشطة أو مسارات الزوار. احتفظ بالوصف للمراجعة أو عدّل نطاقه.');
  if(/مشغل خزف|ورشة خزف|pottery studio/i.test(t))
    warnings.push('مشغل الخزف خارج نطاق المولّد السريع. احتفظ بوصف الأنشطة للمراجعة، ولا تعتمد نموذجًا سكنيًا أو مستودعًا بديلًا.');
  for(const [id,answer] of answers){
    const q=questions.find(item=>item.id===id);
    if(!q || (id==='frontage' && /^الضلع بطول /.test(answer) && !q.options.some(([,v])=>v===answer))){
      conflict='تغيّر الوصف وبقي قرار سابق عن «'+names[id]+'». راجع السطر أو احذفه قبل المتابعة.';
      warnings.push(conflict);
      break;
    }
  }
  return {original,questions,conflict,facts:[...new Set(facts)],warnings};
}
