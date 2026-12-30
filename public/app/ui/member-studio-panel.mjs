// «مشروعي» in the studio's panel (owner 2026-12-17: «ابغى التصميم كامل سهل زي كذا», one engine).
// While the member's version shows in the studio on this page (ui/member-studio.mjs), the panel's
// first tab holds the project's main actions: the review, the versions, the approval, «تعديل
// بالكتابة», the files and the realistic photo. None of them is copied here. The workspace's own
// parts (ui/connected-workspace.mjs) move into the tab while the studio is open and go back to
// their steps when it closes: the same buttons, checks, server calls, cost confirmations and words.
// A version opens through the workspace (memberStudio.workspace.open), as «عرض المجسّم» opens it;
// the realistic photo is ui/photoreal.mjs on the studio's view, with its own cost confirmation.
// The workspace's dialogs stay on screen behind the studio (styles/connected-workspace.css,
// body.acs-member-open). An action that takes the workspace back to its first steps (the
// description, the alternatives) closes the studio there, so the member sees where it went.
import {attachPhotoreal} from './photoreal.mjs';
import {designOrigin,readyDraft} from './design-status.mjs';
import {siteStreets} from '../core/site-streets.mjs';

export const SECTIONS=[['review','المراجعة'],['versions','النسخ'],['approve','الاعتماد'],['edit','تعديل بالكتابة'],['files','الملفات'],['photo','صورة واقعية']];
// The workspace's parts each section holds while the studio is open: [id or .class, ancestor moved].
export const ADOPT={
  status:[['cwLeftRunning'],['cwStatus','.cw-statusbar'],['cwCompleteOpenings'],['cwEditPreview']],
  review:[['cwNotDone'],['cwIssues','section'],['cwAssumptionsCard']],
  // what a design warns of before its approval stands above the approval itself
  approve:[['cwDesignHeed'],['cwApproveTitle','section']],
  edit:[['cwEditApprovalNotice'],['cwChatForm','section'],['cwChoice'],['cwGeneratedVersions'],['cwJobProgress'],['cwLastFailure']],
  files:[['cwExportNote'],['cwOpenApproved'],['.cw-downloads-title'],['cwDownloadsRef'],['cwSectionsNote','p'],['cwExportLevelPick'],['.cw-downloads'],['cwReceiptDownload','details'],['cwDesignFiles']],
  photo:[['cwRenders']]
};

// The project's versions as the panel lists them (newest as the workspace lists them): what each
// offers here. 'open' an approved version's model; 'designer' a designer's draft, its designer's
// model before approval; 'ready' a ready design's draft and 'draft' any other, each its own saved
// model; 'shown' the one in the studio.
export function versionRows(data,{shown=null,labels=new Map()}={}){
  const history=Array.isArray(data?.history)?data.history:[];
  return history.filter(row=>row&&typeof row.revision_id==='string').map(row=>{
    const id=row.revision_id,approved=row.state==='APPROVED';
    const origin=!approved&&designOrigin({history,revision_id:id});
    const designer=!!origin?.direct;
    const selected=id===data?.revision_id;
    // the designer's model from before an edit is not the edit's own
    const inStudio=!!shown&&shown.revision===id&&shown.draft===!approved&&(approved||designer||!!shown.own);
    const action=inStudio?'shown':approved?'open':designer?'designer':readyDraft({history,revision_id:id})?'ready':'draft';
    const label=labels.get(id)||{short:'النسخة '+row.version+' · '+(approved?'معتمدة تخطيطيًا':'مسودة'),text:''};
    return {id,version:row.version,approved,designer,selected,action,short:label.short,more:label.text};
  });
}
export const ACTION_TEXT={draft:'اعرض مجسّمها هنا',open:'اعرضها هنا',designer:'اعرض مجسّم المصمم هنا',ready:'اعرض مجسّمه هنا',shown:'معروضة الآن'};
// What the studio shows, and which version the sections below act on (the workspace's chosen one).
export function studioLine(shown,selected){
  if(!shown)return '';
  if(shown.preview)return 'في الاستوديو: '+shown.preview+(selected?' الأقسام أدناه للنسخة '+selected.version+' المختارة في مشروعك.':'');
  const now=shown.draft?'في الاستوديو: مجسّم '+(shown.ready?'التصميم الجاهز، مسودة':shown.own?'مسودة':'المصمم لمسودة')+' النسخة '+shown.version+'، قبل الاعتماد.':'في الاستوديو: النسخة '+shown.version+' المعتمدة.';
  if(!selected||selected.id===shown.revision)return now+' الأقسام أدناه لهذه النسخة.';
  return now+' الأقسام أدناه للنسخة '+selected.version+' المختارة في مشروعك ('+(selected.approved?'معتمدة تخطيطيًا':'مسودة')+').';
}

const $=id=>document.getElementById(id);
const A=()=>window.ACS||(window.ACS={});
const el=(tag,text,parent,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;parent?.append(n);return n;};
const phone=()=>innerWidth<=820;
const find=([key,up])=>{const n=key.startsWith('.')?document.querySelector('#designWorkspace '+key):$(key);return up?n?.closest(up):n;};

// Only suggest openings where a measured arrival actually meets a stated
// street. Contiguous parking stalls share one clear opening. Keep gaps.
export function arrivalOpenings(site){
  const sides=new Set(siteStreets(site));
  const parts=[];
  for(const f of site.features||[]){
    if(!Array.isArray(f?.rect)||f.rect.length!==4||!f.rect.every(Number.isFinite))continue;
    const [x,z,w,d]=f.rect,kind=String(f.kind||'').toLowerCase();
    const use=/^(parking|parking_stall|carport|driveway)$/.test(kind)?'vehicle':
      /^(truck_court|apron)$/.test(kind)?'service':/^(path|footpath|walkway)$/.test(kind)?'person':null;
    if(!use||w<=0||d<=0)continue;
    const edges=[['N',z,x,w],['S',site.d-z-d,x,w],['W',x,z,d],['E',site.w-x-w,z,d]]
      .filter(([e,gap])=>sides.has(e)&&Math.abs(gap)<=.200001);
    if(edges.length!==1)continue;
    const [edge,,start,length]=edges[0],limit=/^[NS]$/.test(edge)?site.w:site.d;
    if(start<.2||start+length>limit-.2+1e-6)continue;
    parts.push({edge,start,end:start+length,use});
  }
  const result=[];
  for(const p of parts.sort((a,b)=>a.edge.localeCompare(b.edge)||a.start-b.start)){
    const prev=result.at(-1);
    if(prev?.edge===p.edge&&prev.end+.001>=p.start){
      prev.end=Math.max(prev.end,p.end);
      if(p.use!==prev.use)prev.use='service';
    }else result.push(p);
  }
  return result.slice(0,16).map(({edge,start,end,use})=>({edge,start:Math.floor(start*100+.0001)/100,
    width:(Math.ceil(end*100-.0001)-Math.floor(start*100+.0001))/100,use}));
}

// The existing design stays untouched until the member confirms a new draft.
// Positions are offsets on the actual plot, measured from west or north.
function boundaryEditor(model,revision,workspace){
  const site=model.site,w=Number(site.w),d=Number(site.d);
  const dialog=el('dialog','',document.body);dialog.dir='rtl';dialog.id='mpBoundaryEditor';
  dialog.setAttribute('aria-label','إضافة سور للأرض');
  Object.assign(dialog.style,{width:'min(530px,95vw)',maxWidth:'95vw',boxSizing:'border-box',border:'1px solid #a3b6ad',borderRadius:'18px',
    padding:'16px',background:'#fffdf8',color:'#193c36',margin:'auto',maxHeight:'92dvh',overflow:'auto'});
  function row(parent){
    const div=el('div',null,parent);
    Object.assign(div.style,{display:'flex',alignItems:'center',flexWrap:'wrap',justifyContent:'space-between',gap:'8px',marginBottom:'10px'});
    return div;
  }
  function field(tag,parent,text){
    const node=el(tag,text,parent);
    Object.assign(node.style,{background:'#fff',color:'#193c36',padding:'7px',border:'1px solid #b7c8c1',borderRadius:'10px',minHeight:'44px',maxWidth:'100%'});
    if(tag==='button')node.type='button';
    return node;
  }
  const header=row(dialog);
  el('strong','سور الأرض والبوابات',header);
  const close=field('button',header,'إغلاق');close.onclick=()=>dialog.close();
  const sides={N:'الشمال',S:'الجنوب',E:'الشرق',W:'الغرب'};
  const street=siteStreets(site)[0];
  el('p','أرض '+w+' × '+d+' م. السور داخل حدودها بسماكة 20 سم. راجع القيم المقترحة ومسارات الدخول قبل الحفظ.',dialog);
  const canvas=el('canvas',null,dialog);canvas.width=780;canvas.height=468;
  Object.assign(canvas.style,{width:'100%',height:'auto',background:'#f5f3ed',borderRadius:'12px'});
  canvas.setAttribute('aria-label','معاينة السور والبوابات على حدود الأرض');
  el('p','الأخضر للسور والبرتقالي للفتحات. الرمادي للمبنى والأزرق للمواقف والبنفسجي للممرات وساحات الوصول. تُحفظ البوابات القائمة.',dialog);
  const number=(box,title,value)=>{
    const label=el('label',title,box),input=field('input',label);
    input.type='number';input.inputMode='decimal';input.min='.01';input.step='.01';input.value=String(value);input.dir='ltr';
    Object.assign(input.style,{display:'block',width:'86px'});input.oninput=draw;return input;
  };
  const top=row(dialog),height=number(top,'ارتفاع السور بالمتر',2.4);height.max='6';
  const add=field('button',top,'+ فتحة بوابة');
  const holder=el('div',null,dialog),entries=[];
  const message=el('p','',dialog);message.setAttribute('role','status');
  const bottom=row(dialog),save=field('button',bottom,'حفظ السور في مسودة جديدة');
  Object.assign(save.style,{background:'#174e42',color:'white',width:'100%'});
  const original=[...(site.features||[]).filter(f=>/gate|بوابة/i.test(f.kind+' '+f.name)),...(site.gates||[])];
  function inserted(){
    return entries.map(e=>({edge:e.side.value,use:e.use.value,start:e.start.valueAsNumber,width:e.width.valueAsNumber}));
  }
  function draw(){
    const c=canvas.getContext('2d'),s=Math.min(610/w,350/d),x=(780-w*s)/2,z=(468-d*s)/2;
    c.clearRect(0,0,780,468);
    function fill(rect,colour){
      if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isFinite))return;
      c.fillStyle=colour;c.fillRect(x+rect[0]*s,z+rect[1]*s,rect[2]*s,rect[3]*s);
    }
    fill([0,0,w,d],'white');
    const level=model.levels?.find(l=>l.index===0);
    for(const room of model.floors?.[level?.template]?.rooms||[])fill(room.rect,'#cac9c2');
    for(const f of site.features||[]){
      if(/parking|موقف/i.test(f.kind+' '+f.name))fill(f.rect,'#bdd9f0');
      if(/^(path|walkway|footpath|truck_court|driveway|apron)$/.test(f.kind))fill(f.rect,'#d7c7e4');
    }
    c.strokeStyle='#22574c';c.lineWidth=9;c.strokeRect(x,z,w*s,d*s);
    c.textAlign='center';c.font='26px sans-serif';
    for(const [key,a,b] of [['N',390,34],['S',390,449],['W',x-47,244],['E',780-x+47,244]]){
      c.fillStyle=key===street?'#96541f':'#245a4c';c.fillText(sides[key]+(key===street?' · شارع':''),a,b,a===390?330:80);
    }
    const line=(edge,start,width)=>{
      const horizontal=edge==='N'||edge==='S',a=x+(edge==='E'?w:horizontal?start:0)*s,b=z+(edge==='S'?d:horizontal?0:start)*s;
      c.strokeStyle='#d58234';c.lineWidth=14;c.beginPath();c.moveTo(a,b);c.lineTo(a+(horizontal?width*s:0),b+(horizontal?0:width*s));c.stroke();
    };
    const placed=[];
    let problem='';
    for(const g of original){
      const r=g.rect,edge=String(g.edge||'').toUpperCase()[0];
      if(!Object.hasOwn(sides,edge))continue;
      const j=edge==='N'||edge==='S'?0:1;
      const start=g.span?.[0]??r?.[j]??(g.x??g.z??g.offset)-(g.width??g.width_m)/2,width=g.span?g.span[1]-start:r?.[j+2]??g.width??g.width_m;
      if(Number.isFinite(start+width)){line(edge,start,width);placed.push({edge,start,width});}
    }
    for(const g of inserted()){
      const {edge,start,width}=g;
      if(!Object.hasOwn(sides,edge)||!Number.isFinite(start+width)||width<=0||start<.2||start+width>(/^[NS]$/.test(edge)?w:d)-.2+1e-6){
        problem='حدّد الضلع والعرض واترك ٢٠ سم على الأقل عند كل ركن.';continue;
      }
      if(placed.some(p=>p.edge===edge&&p.start<=start+width&&start<=p.start+p.width))problem='اترك مسافة بين فتحات البوابات.';
      placed.push(g);line(edge,start,width);
    }
    if(!height.checkValidity()||!(height.valueAsNumber>0))problem='أدخل ارتفاعًا أكبر من صفر وحتى ٦ م.';
    if(!entries.length&&!original.length)problem='أضف بوابة للوصول من الشارع.';
    message.textContent=problem||'مجاني. ستبقى النسخة الحالية محفوظة، وتحتاج المسودة مراجعة واعتمادًا.';
    save.disabled=!!problem;
    add.disabled=entries.length>=16;
  }
  function gate(proposed){
    const box=el('fieldset',null,holder);Object.assign(box.style,{padding:'8px',minWidth:'0',border:'1px solid #d6ded8',borderRadius:'12px',marginBottom:'10px'});
    const pick=(p,name,options)=>{
      const select=field('select',p);select.setAttribute('aria-label',name);
      for(const [value,label]of Object.entries(options)){const opt=el('option',label,select);opt.value=value;}
      select.onchange=draw;return select;
    };
    const line=row(box),use=pick(line,'نوع البوابة',{person:'مشاة',vehicle:'سيارات',service:'خدمة'});
    const side=pick(line,'ضلع البوابة',{'':'اختر الضلع',...sides});side.value=street||'';
    const remove=field('button',line,'حذف');
    const coords=row(box),start=number(coords,'بداية الفتحة (م)',''),width=number(coords,'عرض الفتحة (م)',1.5);
    if(proposed){use.value=proposed.use;side.value=proposed.edge;start.value=proposed.start;width.value=proposed.width;}
    const hint=el('small','',box);
    function explain(){
      hint.textContent=side.value?(/^[NS]$/.test(side.value)?'قِس البداية من الركن الغربي باتجاه الشرق.':'قِس البداية من الركن الشمالي باتجاه الجنوب.'):'اختر جهة الدخول أولًا.';
      draw();
    }
    const data={use,side,start,width};entries.push(data);
    remove.onclick=()=>{entries.splice(entries.indexOf(data),1);box.remove();draw();};
    side.onchange=explain;
    use.onchange=()=>{width.value=use.value==='person'?'1.5':'4';draw();};
    explain();
  }
  add.onclick=()=>gate();
  const proposed=original.length?[]:arrivalOpenings(site);
  if(proposed.length){
    el('small','اقترحنا فتحات بمحاذاة مسارات الوصول والمواقف على الشارع. أضف مدخل المشاة أو الخدمة إن لم يظهر.',holder);
    proposed.forEach(gate);
  }else if(!original.length)gate();else draw();
  save.onclick=()=>{
    draw();if(save.disabled)return;
    const body={action:'add_boundary',expected_head:revision,confirmed:true,height:height.valueAsNumber,gates:inserted()};
    const v=workspace.view();
    if(v.busy||v.pending||v.state?.head!==revision||v.state?.revision_id!==revision||model!==A().exportModel())return;
    dialog.close();
    workspace.boundary(async(api,render,show,status)=>{
      const data=await api(body);
      await render(data);
      status('حُفظ السور في مسودة جديدة. راجع مسارات المشاة والسيارات والفتحات قبل الاعتماد.');
      await show(data.head);
    });
  };
  dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();close.focus();
}

// studio(): the member's studio (ui/member-studio.mjs memberStudio), read when it is used.
export function createMemberPanel(studio){
  let panel=null,tab=null,moved=[],sections={},stepWatch=null,followed=null,drawn='',photoKey='',photoBar=null,onConfig,scale=1,chosen=false,failed=false;
  const bridge=()=>studio()?.workspace||null;
  const view=()=>bridge()?.view?.()||null;
  const shownView=()=>{const s=studio()?.inspect?.();return s?.open?{own:s.own,ready:s.ready,revision:s.revision,version:s.version,draft:s.draft,designer:s.designer,preview:s.preview}:null;};

  // A single local preview at a time. Use a separate lens and leave the
  // photoreal bar (including its configuration request) completely alone.
  let savedModel=null,savedRevision=null,preview=null;
  function clearViews(){
    savedModel=null;savedRevision=null;preview?.remove();preview=null;
    $('mpSavedViews')?.remove();
  }
  function syncViews(model,revision){
    if(model===savedModel&&revision===savedRevision)return;
    clearViews();
    if(!revision||!Array.isArray(model?.meta?.views)||!model.meta.views.length)return;
    const current=()=>A().exportModel?.()===model&&shownView()?.revision===revision&&
      view()?.state?.revision_id===revision;
    let views,rows;
    try{views=A().studioSavedViews?.(current);rows=views?.list();}catch{return;}
    if(!rows?.length)return;
    savedModel=model;savedRevision=revision;
    const group=el('details',null,null,'mp-sec');
    group.id='mpSavedViews';group.setAttribute('name','acsMember');$('mpStatus').after(group);
    el('summary','مشاهد النموذج ('+rows.length+')',group);
    const body=el('div',null,group,'mp-body');
    el('p','زوايا من مخططك بعدسة الاستوديو. تظهر مؤقتًا على جهازك دون إرسال الصور. قد تغيب بعض العناصر الخارجية.',body,'note');
    const note=views.barriers?'الحواجز توضيحية بمقاساتها المسجلة والأبواب معروضة مغلقة. لا تثبت اللقطة الخصوصية.':'معاينة تقريبية. قد لا تظهر بعض العناصر الخارجية.';
    const status=el('p','',body,'note');status.setAttribute('role','status');
    for(const {name,label} of rows){
      const b=el('button',label,body,'cw-quiet');b.type='button';b.dir='auto';
      b.onclick=()=>{
        if(!current())return;
        status.textContent='';
        try{
          const ratio=Math.min(1,1200/Math.max(innerWidth,innerHeight));
          const picture=views.still(name,ratio,source=>{
            const c=document.createElement('canvas');
            c.width=source.width;c.height=source.height;
            c.getContext('2d').drawImage(source,0,0);
            c.setAttribute('role','img');c.setAttribute('aria-label',label);return c;
          });
          if(!picture||!current())throw Error();
          const dialog=el('dialog',null,document.body);
          preview=dialog;dialog.id='mpSavedPreview';dialog.dir='rtl';dialog.setAttribute('aria-label',label);
          const close=el('button','إغلاق',dialog);close.type='button';close.onclick=()=>dialog.close();
          el('strong',label,dialog).dir='auto';dialog.append(picture);el('p',note,dialog,'note');
          dialog.onclose=()=>{dialog.remove();if(preview===dialog)preview=null;};
          dialog.onkeydown=e=>{if(e.key==='Escape')e.stopPropagation();};
          dialog.showModal();close.focus();
        }catch{preview?.remove();preview=null;status.textContent='تعذّر عرض المشهد الآن. افتح المجسّم واخرج من وضع المشي ثم أعد المحاولة.';}
      };
    }
  }

  function mount(){
    if(panel)return;
    const tabs=document.querySelector('#left .tabs'),body=document.querySelector('#left .body');
    if(!tabs||!body)return;
    tab=el('button','مشروعي',null);tab.type='button';tab.id='acsTabMember';tab.setAttribute('role','tab');tab.dataset.tab='member';
    tab.setAttribute('aria-controls','acsPanelMember');tab.setAttribute('aria-selected','false');tab.tabIndex=-1;
    tabs.prepend(tab);tab.addEventListener('click',select);
    // the member's own choice of tab; a model opening shows «النموذج» (workspace-ui-wiring.js setModel)
    tabs.addEventListener('click',event=>{const b=event.target.closest?.('button[role=tab]');if(b)chosen=b===tab;});
    // the studio's other tabs (ui/workspace-ui-wiring.js showTab) take the class away
    new MutationObserver(syncTabs).observe(tab,{attributes:true,attributeFilter:['class']});
    panel=el('div',null,null,'acs-hidden');panel.id='acsPanelMember';panel.dataset.panel='member';
    panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby','acsTabMember');panel.tabIndex=0;
    body.prepend(panel);
    const line=el('p','',panel,'note mp-shown');line.id='mpShown';line.tabIndex=-1;
    el('div',null,panel,'mp-status').id='mpStatus';
    const boundary=el('button','إضافة سور وبوابات',panel,'cw-quiet');
    boundary.id='mpBoundary';boundary.type='button';boundary.hidden=true;
    boundary.onclick=()=>boundaryEditor(A().exportModel(),shownView().revision,bridge());
    for(const [key,title] of SECTIONS){
      const box=el('details',null,panel,'mp-sec');box.dataset.sec=key;box.id='mpSec-'+key;box.setAttribute('name','acsMember');
      const summary=el('summary',null,box);el('span',title,summary,'mp-title');
      const badge=el('span','',summary,'mp-badge');badge.id='mpBadge-'+key;
      sections[key]={box,body:el('div',null,box,'mp-body'),badge};
    }
    const versions=sections.versions.body;
    el('ul',null,versions,'mp-versions').id='mpVersions';
    el('p','اعرض مجسّم أي مسودة هنا قبل اعتمادها؛ أما ملفاتها المعتمدة فبعد الاعتماد.',versions,'note');
    const draftFiles=el('p','',sections.files.body,'note mp-draft-files');draftFiles.id='mpDraftFiles';draftFiles.hidden=true;
    const photo=el('div',null,sections.photo.body,'mp-photo');photo.id='mpPhoto';
    sections.photo.box.addEventListener('toggle',()=>{if(sections.photo.box.open)photoSync();});
    // «اطلب إصلاحها بالكتابة» fills the edit box: the edit opens with it.
    let typed='';
    panel.addEventListener('click',()=>{typed=$('cwChat')?.value??'';},true);
    panel.addEventListener('click',()=>{const chat=$('cwChat');if(chat&&chat.value!==typed&&!sections.edit.body.contains(document.activeElement)&&chat.closest('#acsPanelMember'))edit();});
    // Esc folds the open section on a wide screen (on a phone it closes the sheet: boot/engine-guard.js).
    panel.addEventListener('keydown',event=>{
      if(event.key!=='Escape'||phone()||event.defaultPrevented)return;
      const box=event.target.closest?.('details.mp-sec[open]');if(!box)return;
      event.preventDefault();event.stopPropagation();box.open=false;box.querySelector('summary').focus();
    });
    // A dialog's Esc closes the dialog only, not the sheet behind it.
    $('designWorkspace')?.addEventListener('keydown',event=>{if(event.key==='Escape'&&document.body.classList.contains('acs-member-open'))event.stopPropagation();});
    // The sheet opened on a phone: the focus goes into it; the model stays in view above it.
    new MutationObserver(sheet).observe($('left'),{attributes:true,attributeFilter:['class']});
    addEventListener('resize',()=>{if(studio()?.inspect?.().open)squeeze();});
  }
  function select(){
    if(!panel)return;
    chosen=true;
    for(const b of document.querySelectorAll('#left .tabs button'))b.classList.toggle('active',b===tab);
    for(const p of document.querySelectorAll('[data-panel]'))p.classList.toggle('acs-hidden',p!==panel);
    const body=document.querySelector('#left .body');if(body)body.scrollTop=0;
    syncTabs();
  }
  function syncTabs(){
    for(const b of document.querySelectorAll('#left .tabs button[role=tab]')){const on=b.classList.contains('active');b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;}
  }
  let wasOpen=false;
  function sheet(){
    const open=$('left')?.classList.contains('open');
    if(open===wasOpen)return;wasOpen=open;
    if(!studio()?.inspect?.().open||!phone())return;
    squeeze();
    if(open&&!$('left').contains(document.activeElement))(tab?.classList.contains('active')?tab:document.querySelector('#left .tabs button.active'))?.focus({preventScroll:true});
  }
  // On a phone the open sheet covers the screen's lower half: the studio draws its picture above it.
  function squeeze(){
    const left=$('left'),on=phone()&&left?.classList.contains('open')&&studio()?.inspect?.().open;
    scale=A().guestSqueeze?.(on?left.offsetTop:null)??1;
  }

  // The studio opened: the workspace's parts move in, and the tab is the panel's first.
  function adopt(){
    mount();if(!panel)return;
    if(!moved.length){
      for(const [key,list] of Object.entries(ADOPT)){
        const host=key==='status'?$('mpStatus'):sections[key].body;
        for(const spec of list){
          const node=find(spec);if(!node||panel.contains(node))continue;
          const mark=document.createComment('acs-member-panel');node.before(mark);host.append(node);
          moved.push([node,mark]);
        }
      }
      const files=sections.files.body;
      if(!sections.files.extra){
        // the version's model file, as the approved viewer's tools offer it (exportFile('model'))
        const row=el('div',null,null,'cw-actions mp-model-file');const b=el('button','ملف نموذج النسخة (JSON)',row);b.type='button';b.id='mpModelFile';
        b.addEventListener('click',()=>bridge()?.download?.('model'));
        sections.files.extra=row;
      }
      (files.querySelector('.cw-downloads')||files.lastChild)?.after(sections.files.extra);
      const note=files.querySelector('#cwExportNote');if(note)note.after($('mpDraftFiles'));else files.prepend($('mpDraftFiles'));
      if(!phone()&&!panel.querySelector('details.mp-sec[open]'))sections.review.box.open=true;
      // the workspace moved to its first steps from here: shown there
      const top=$('designWorkspace');
      stepWatch=new MutationObserver(()=>{const at=top?.querySelector('[data-step][aria-current]')?.dataset.step;if(at==='1'||at==='2')studio()?.closeHere?.();});
      if(top)stepWatch.observe(top,{subtree:true,attributes:true,attributeFilter:['aria-current']});
    }
    drawn='';sync();
  }
  function release(){
    clearViews();
    stepWatch?.disconnect();stepWatch=null;
    const card=$('cwEditPreview');if(card)card.hidden=!card.childElementCount;
    for(const [node,mark] of moved.reverse())if(mark.parentNode)mark.replaceWith(node);
    moved=[];followed=null;drawn='';chosen=false;failed=false;
    if(photoBar){photoBar.bar?.remove();photoBar=null;photoKey='';const g=view()?.renders;if(g)g.onConfig=onConfig;}
    A().guestSqueeze?.(null);scale=1;
  }

  // The workspace changed (its approval sync, ui/connected-workspace.mjs syncApproval): the
  // panel says it. An approved version chosen in the workspace (approved here, «افتح النسخة
  // المعتمدة») opens in the studio once.
  function sync(){
    if(!panel||!moved.length)return;
    const v=view(),data=v?.state,shown=shownView();
    const labels=new Map([...($('cwRevision')?.options||[])].map(o=>[o.value,{short:o.dataset.short||o.textContent,text:o.textContent.slice((o.dataset.short||'').length).replace(/^ · /,'')}]));
    const rows=versionRows(data,{shown,labels}),selected=rows.find(r=>r.selected)||null;
    // the design's own parts, read from the page: its warnings before approval, its files, a paid result kept
    // beside a newer version, a request that failed. The last two wait in «تعديل بالكتابة»: said on its heading
    const design={kept:['cwChoice','cwGeneratedVersions'].some(id=>$(id)?.hidden===false),heed:$('cwDesignHeed')?.querySelectorAll('li').length||0,files:$('cwDesignFiles')?.hidden===false,failed:$('cwLastFailure')?.hidden===false};
    const key=JSON.stringify([rows,shown,!!v?.busy,!!v?.pending,design]);
    if(key!==drawn){drawn=key;draw(rows,selected,shown,v,design);}
    const issues=[...($('cwIssues')?.children||[])];
    const fix=issues.filter(li=>li.dataset.severity==='fix').length,info=issues.filter(li=>li.dataset.severity==='info').length;
    sections.review.badge.textContent=[fix?'يحتاج إصلاحًا: '+fix:'',info?'للعلم: '+info:''].filter(Boolean).join(' · ');
    const model=A().exportModel?.(),site=model?.site;
    syncViews(shown&&shown.revision===selected?.id?model:null,shown?.revision);
    const boundary=$('mpBoundary');
    boundary.hidden=!(shown&&shown.revision===selected?.id&&shown.revision===data?.head&&site?.w>0&&site?.d>0
      &&!data?.plan_source&&!model.meta?.acs_plan_source&&site.boundary_wall!==true
      &&(!site.boundary_wall_h||site.boundary_wall===false)&&bridge()?.boundary);
    boundary.disabled=!!v?.busy||!!v?.pending;
    const extra=$('mpModelFile');if(extra)extra.disabled=!!v?.busy||!selected?.approved;
    if(!selected?.approved)followed=null;
    if(shown&&selected?.approved&&!v?.busy&&!v?.pending&&!(shown.revision===selected.id&&!shown.draft)&&followed!==selected.id){
      followed=selected.id;setTimeout(()=>{if(studio()?.inspect?.().open)bridge()?.open?.(selected.id);},0);
    }
    const card=$('cwEditPreview');
    if(card)card.hidden=!card.childElementCount||!data?.edit_preview||!!(shown?.own&&shown.revision===selected?.id);
    if(shown?.own||shown?.revision!==selected?.id){
      sections.photo.box.open=false;sections.photo.box.hidden=true;
      if(photoBar){photoBar.bar?.remove();photoBar=null;photoKey='';const g=view()?.renders;if(g)g.onConfig=onConfig;}
    }else {sections.photo.box.hidden=false;if(sections.photo.box.open)photoSync();}
  }
  function draw(rows,selected,shown,v,design){
    $('mpShown').textContent=studioLine(shown,selected);
    const list=$('mpVersions');list.replaceChildren();
    for(const row of rows){
      const li=el('li',null,list,'mp-version');li.dataset.revision=row.id;
      if(row.selected)li.setAttribute('aria-current','true');
      const words=el('div',null,li,'mp-version-words');el('strong',row.short,words);if(row.more)el('span',row.more,words,'mp-version-more');
      if(row.action==='shown'){el('span',ACTION_TEXT[row.action],li,'mp-now');continue;}
      const action=ACTION_TEXT[row.action];
      const go=el('button',action,li,'cw-primary');go.type='button';
      go.setAttribute('aria-label',action+': النسخة '+row.version);go.disabled=!!v?.busy;
      go.addEventListener('click',()=>{followed=row.id;bridge()?.open?.(row.id);});
    }
    sections.versions.badge.textContent=rows.length?'عددها '+rows.length:'';
    sections.approve.badge.textContent=selected?(selected.approved?'معتمدة تخطيطيًا':'مسودة'+(design.heed?' · تنبيهات: '+design.heed:'')):'';
    sections.edit.badge.textContent=v?.pending?'مهمة جارية':[design.kept?'نتيجة محفوظة لم تُستخدم بعد':'',design.failed?'طلب لم يكتمل':''].filter(Boolean).join(' · ');
    // the status line points to the card of a failed request: its section opens with it
    if(design.failed&&!failed)sections.edit.box.open=true;
    failed=design.failed;
    const draft=!!selected&&!selected.approved;
    sections.files.badge.textContent=!draft?'':design.files?'ملفات التصميم':'بعد الاعتماد';
    sections.files.box.classList.toggle('mp-locked',draft);
    $('mpDraftFiles').hidden=!draft;
    $('mpDraftFiles').textContent=draft?'النسخة '+selected.version+' مسودة: لا ملفات معتمدة لها قبل اعتمادها.'+(design.files?' ما سلّمه المصمم متاح أدناه.':''):'';
  }
  // «صورة واقعية»: ui/photoreal.mjs on the studio's own view, opened with its section (it asks
  // the service only then), for the model shown: the approved file's, or the designer's draft.
  function photoSync(){
    const shown=shownView(),v=view(),host=$('mpPhoto');if(!shown||!host||shown.own||shown.revision!==v?.state?.revision_id)return;
    const source=shown.designer?'designer':'approved',key=source+':'+shown.revision;
    if(key===photoKey&&photoBar?.bar?.isConnected)return;
    photoKey=key;
    const current=()=>photoKey===key&&host.acsStill===still&&shownView()?.revision===shown.revision&&!shownView()?.own
      &&view()?.projectId===v.projectId&&view()?.state?.revision_id===shown.revision;
    const still=(ratio,read)=>current()?A().studioStill?.(ratio,read)??null:null;
    host.acsStill=still;
    host.acsViews=null;
    try{host.acsViews=A().studioAlbum?.(current)??null;}
    catch{/* A model without usable album geometry still has the single view and the board. */}
    host.acsCutaway=()=>['cutaway','top'].includes(A().guestViewState?.()?.mode);
    host.acsExterior=()=>A().guestView?.('exterior');
    host.acsCanvas=document.querySelector('#app canvas');
    host.acsBoard=typeof A().openPresentationBoard==='function'?options=>A().openPresentationBoard({
      ...options,fromDrawing:!!v.state?.plan_source,project:$('cwProject')?.selectedOptions?.[0]?.dataset?.name,
      current
    }):null;
    if(v?.renders&&!photoBar)onConfig=v.renders.onConfig;
    photoBar=attachPhotoreal(host,{projectId:()=>current()?v.projectId:'',revisionId:shown.revision,source,gallery:v?.renders||null});
  }
  // Notes carried from the model tools: written in «تعديل بالكتابة» here, nothing sent.
  function edit(text){
    if(text!=null)studio()?.carry?.(text);
    select();
    if(phone())A().setProjectPanelOpen?.(true);
    sections.edit.box.open=true;
    const chat=$('cwChat');chat?.scrollIntoView?.({block:'center'});chat?.focus({preventScroll:true});
  }
  // After a version opens: the focus stays in the panel on a wide screen, else the way back.
  function focusAfter(first){
    if(!first&&!phone()){
      if($('left')?.contains(document.activeElement))return;
      if(panel&&!panel.classList.contains('acs-hidden')){$('mpShown').focus({preventScroll:true});return;}
    }
    $('memberBack')?.focus({preventScroll:true});
  }
  return {mount,select,adopt,release,sync,edit,focusAfter,squeeze,chosen:()=>chosen,inspect:()=>({moved:moved.length,followed,photo:photoKey,squeeze:scale})};
}
