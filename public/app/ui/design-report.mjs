// The designer's report on the page, moved out of connected-workspace.mjs (its size cap): the
// words he reads in place of the designer's, the lead that says whose account it is, and the
// Markdown drawn from text nodes. The page gives the words of the open version and what a
// press on «تنزيل التقرير نصًا» does.
import {scrollMotion} from './design-status.mjs';
import {notesCount} from './review-words.mjs';
// Launch QA 2026-12-02 (P-8): the designer's report said «لا توجد أي ملاحظة مانعة»
// while ACS's review blocked approval, so the owner read two verdicts. The report
// is the designer's account of his own checks; the review is ACS's, and decides.
export const reportLead=findings=>{const fix=(Array.isArray(findings)?findings:[]).filter(f=>f&&f.severity!=='advisory').length;return 'هذا تقرير المصمم عن عمله وفحوصه هو. مراجعة ACS («ملاحظات المراجعة») فحص مستقل تجريه المنصة نفسها، وهي التي تقرر الاعتماد: إن قال التقرير إنه لا توجد ملاحظة مانعة وذكرت المراجعة ملاحظة تحتاج إصلاحًا، فالمرجع المراجعة.'+(fix?' في مراجعة النسخة المفتوحة الآن '+(fix===1?'ملاحظة واحدة تحتاج إصلاحًا':notesCount(fix)+' تحتاج إصلاحًا')+'.':'');};
// The report on the page: headings, paragraphs, lists, tables, quotes and bold,
// built from text nodes only (the designer's Markdown is never read as HTML).
// The designer's report as the owner reads it (live QA 2026-12-02: «CONCEPT DESIGN -
// NOT FOR CONSTRUCTION OR PERMIT», «acs_validate · review_building», «issues(every=True,
// doors mirrored)»): ACS's checks by name, the files by what they are, the storeys and
// the site in words, ids as ownerText says them. The engineer view and the file
// «report.md (الملف كما كتبه المصمم)» keep it as written.
const REPORT_FILES={'building.json':'ملف المبنى','checks.json':'ملف الفحوص','program.json':'برنامج الطلب','plans.pdf':'المخططات (PDF)',
  'plans.dxf':'ملف AutoCAD','model.glb':'المجسّم','report.md':'هذا التقرير','plan_reading.md':'قراءة المخطط'};
const REPORT_FILE_NAMED=/(ملف المبنى|ملف الفحوص|برنامج الطلب)((?:\s+(?:النهائي|المحفوظ|الأخير))?)\s*(?:\(\s*((?:building|checks|program)\.json)\s*\)|((?:building|checks|program)\.json)(?![A-Za-z0-9_]))/g;
const REPORT_WORDS={momah:'وزارة البلديات والإسكان',renders:'الصور',default_check:'الفحص الافتراضي',check:'الفحص',clinic:'عيادة',hospital:'مستشفى',warehouse:'مستودع',
  villa:'فيلا',apartment:'عمارة سكنية',residential:'سكني','dock shelter':'مظلة الرصيف','dock leveller':'معادل الرصيف','dock leveler':'معادل الرصيف'};
const REPORT_WORD=new RegExp('(?<![A-Za-z0-9_])('+Object.keys(REPORT_WORDS).sort((a,b)=>b.length-a.length).join('|')+')(?![A-Za-z0-9_])(\\/)?','gi');
const STOREY_WORDS=['الدور الأرضي','الدور الأول','الدور الثاني','الدور الثالث','الدور الرابع','الدور الخامس'];
// ownerText, moduleWord, moduleCall: the open version's own words (connected-workspace.mjs).
export function ownerReport(text,{engineer=false,ownerText,moduleWord,moduleCall}){
  if(engineer)return String(text);
  const out=[];
  for(const raw of String(text).replace(/\r\n?/g,'\n').split('\n')){
    const line=ownerText(raw
      .replace(/CONCEPT\s+DESIGN\s*[-–—]+\s*NOT\s+FOR\s+CONSTRUCTION(?:\s+OR\s+PERMIT)?/gi,'تصميم مبدئي — ليس للتنفيذ ولا للترخيص')
      // «acs_validate · review_building:» and «acs_plot_rules · resolve+check (street N 15 m stated):»: the check's name.
      .replace(/(?<![A-Za-z0-9_])(acs_[a-z0-9_]+|warehouse_planning)\s*·\s*([^:\n]*):/g,(all,name,fn)=>moduleWord(name,'.'+fn.trim())+':')
      // «من ملف المبنى النهائي building.json» (round 5): the file is named once, not «ملف المبنى النهائي ملف المبنى».
      .replace(REPORT_FILE_NAMED,(all,word,tail,inBrackets,file)=>REPORT_FILES[inBrackets||file]===word?word+tail:all)
      .replace(/(?<![A-Za-z0-9_])(building|checks|program|plans|model|report|plan_reading)\.(json|pdf|dxf|glb|md)(?![A-Za-z0-9_])/g,all=>REPORT_FILES[all]||all)
      .replace(/(?<![A-Za-z0-9_])L(\d)(?![A-Za-z0-9_])/g,(all,n)=>STOREY_WORDS[Number(n)]||'الدور '+n)
      .replace(/(?<![A-Za-z0-9_])ROOF(?![A-Za-z0-9_])/g,'السطح').replace(/(?<![A-Za-z0-9_])SITE(?![A-Za-z0-9_])/g,'الموقع')
      .replace(/(?<![A-Za-z0-9_])CAM_\d+_/g,'')
      .replace(moduleCall,(all,name,call)=>moduleWord(name,call))
      .replace(REPORT_WORD,(all,word)=>REPORT_WORDS[word.toLowerCase()]||all))
      .replace(/\s*\(\s*[A-Za-z][^()\u0600-\u06FF]*\)/g,'');
    if(/^\s*[-*]\s/.test(line)&&out.at(-1)===line)continue;   // the same check said twice
    out.push(line);
  }
  return out.join('\n');
}
// text: the report in his words; findings: the review's, for the lead; save(text): its download.
export function showReport(box,{text,findings,opener,el,save:keep}){
  if(!box)return;
  box.replaceChildren();box.dataset.opener=opener?.dataset.designFile||'';
  const head=el('div',null,box,'cw-report-head');el('h3','تقرير التصميم',head).id='cwReportTitle';
  el('p',reportLead(findings),box,'cw-report-lead').dataset.reportLead='true';
  const actions=el('div',null,head,'cw-actions');
  const save=el('button','تنزيل التقرير نصًا',actions);save.type='button';
  save.addEventListener('click',()=>keep(plainMarkdown(text)));
  const close=el('button','إغلاق التقرير',actions);close.type='button';close.addEventListener('click',()=>{closeReport(box);opener?.focus?.();});
  const body=el('div',null,box,'cw-report-body');renderMarkdown(text,body,el);
  if(!body.childElementCount)el('p','التقرير فارغ.',body,'cw-muted');
  box.hidden=false;
  box.scrollIntoView?.({block:'start',behavior:scrollMotion()});
  close.focus({preventScroll:true});
}
export function closeReport(box){if(box){box.hidden=true;box.replaceChildren();}}
function renderMarkdown(source,host,el){
  const lines=String(source).replace(/\r\n?/g,'\n').slice(0,200000).split('\n');
  let list=null,para=null,table=null,code=null;
  const flush=()=>{list=null;para=null;table=null;};
  const inline=(text,parent)=>{
    for(const part of String(text).replace(/\[([^\]]+)\]\([^)]*\)/g,'$1').split(/(\*\*[^*]+\*\*|`[^`]+`)/)){
      if(!part)continue;
      if(/^\*\*[^*]+\*\*$/.test(part))el('strong',part.slice(2,-2),parent);
      else if(/^`[^`]+`$/.test(part))el('code',part.slice(1,-1),parent);
      else parent.append(document.createTextNode(part.replace(/(^|\s)[*_]([^*_\s][^*_]*)[*_](?=\s|$)/g,'$1$2')));
    }
  };
  for(const raw of lines){
    if(code){if(/^\s*```/.test(raw))code=null;else code.textContent+=raw+'\n';continue;}
    if(/^\s*```/.test(raw)){flush();code=el('pre',null,host);continue;}
    const line=raw.trimEnd();let m;
    if(!line.trim()){flush();continue;}
    if((m=/^\s*(#{1,6})\s+(.*)$/.exec(line))){flush();inline(m[2].replace(/\s+#+$/,''),el(m[1].length<=2?'h3':'h4',null,host));continue;}
    if(/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)){flush();el('hr',null,host);continue;}
    if((m=/^\s*\|(.*)\|\s*$/.exec(line))){
      const cells=m[1].split('|').map(c=>c.trim());
      if(cells.every(c=>/^:?-{2,}:?$/.test(c)))continue;   // the rule under a header
      const first=!table;
      if(first){flush();table=el('table',null,el('div',null,host,'cw-table-wrap'));}
      const row=el('tr',null,table);for(const c of cells)inline(c,el(first?'th':'td',null,row));
      continue;
    }
    if((m=/^\s*(?:[-*+]|(\d+)[.)])\s+(.*)$/.exec(line))){
      const tag=m[1]?'OL':'UL';
      if(list?.tagName!==tag){flush();list=el(tag.toLowerCase(),null,host);}
      inline(m[2],el('li',null,list));continue;
    }
    if((m=/^\s*>\s?(.*)$/.exec(line))){flush();inline(m[1],el('blockquote',null,host));continue;}
    list=null;table=null;
    if(para)para.append(document.createTextNode(' '));else para=el('p',null,host);
    inline(line.trim(),para);
  }
}
function plainMarkdown(text){
  return String(text).replace(/\r\n?/g,'\n').split('\n')
    .filter(line=>!/^\s*```/.test(line)&&!/^\s*\|?(\s*:?-{2,}:?\s*\|)+\s*(:?-{2,}:?)?\s*$/.test(line))
    .map(line=>line.replace(/^\s*#{1,6}\s+/,'').replace(/\*\*([^*]+)\*\*/g,'$1').replace(/`([^`]+)`/g,'$1').replace(/\[([^\]]+)\]\([^)]*\)/g,'$1')
      .replace(/^\s*\|(.*)\|\s*$/,(all,cells)=>cells.split('|').map(c=>c.trim()).join(' · ')))
    .join('\n');
}
