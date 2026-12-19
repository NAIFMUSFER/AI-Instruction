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
import {designOrigin} from './design-status.mjs';

export const SECTIONS=[['review','المراجعة'],['versions','النسخ'],['approve','الاعتماد'],['edit','تعديل بالكتابة'],['files','الملفات'],['photo','صورة واقعية']];
// The workspace's parts each section holds while the studio is open: [id or .class, ancestor moved].
export const ADOPT={
  status:[['cwStatus','.cw-statusbar'],['cwEditPreview']],
  review:[['cwNotDone'],['cwIssues','section'],['cwAssumptionsCard']],
  approve:[['cwApproveTitle','section']],
  edit:[['cwEditApprovalNotice'],['cwChatForm','section'],['cwChoice'],['cwJobProgress'],['cwLastFailure']],
  files:[['cwExportNote'],['cwOpenApproved'],['cwDownloadsRef'],['cwSectionsNote','p'],['cwExportLevelPick'],['.cw-downloads'],['cwReceiptDownload','details']]
};

// The project's versions as the panel lists them (newest as the workspace lists them): what each
// offers here. 'open' an approved version's model; 'designer' a designer's draft, its designer's
// model before approval; 'review' any other draft, chosen for its review (its model and files come
// after approval); 'shown' the one in the studio; 'selected' a draft already chosen.
export function versionRows(data,{shown=null,labels=new Map()}={}){
  const history=Array.isArray(data?.history)?data.history:[];
  return history.filter(row=>row&&typeof row.revision_id==='string').map(row=>{
    const id=row.revision_id,approved=row.state==='APPROVED';
    const origin=!approved&&designOrigin({history,revision_id:id});
    const designer=!!origin?.direct;
    const selected=id===data?.revision_id,inStudio=!!shown&&shown.revision===id&&shown.draft===!approved;
    const edited=selected&&data.edit_preview?.revision_id===id&&!approved;
    const action=edited&&!(inStudio&&shown?.edited)?'edited':inStudio?'shown':approved?'open':designer?'designer':origin?.job?'earlier':selected?'selected':'review';
    const label=labels.get(id)||{short:'النسخة '+row.version+' · '+(approved?'معتمدة تخطيطيًا':'مسودة'),text:''};
    return {id,version:row.version,approved,designer,selected,action,short:label.short,more:label.text};
  });
}
export const ACTION_TEXT={earlier:'افتح النسخة للمراجعة',edited:'معاينة المسودة بعد التعديل',open:'اعرضها هنا',designer:'اعرض مجسّم المصمم هنا',review:'اخترها للمراجعة',shown:'معروضة الآن',selected:'مختارة للمراجعة'};
// What the studio shows, and which version the sections below act on (the workspace's chosen one).
export function studioLine(shown,selected){
  if(!shown)return '';
  if(shown.preview)return 'في الاستوديو: '+shown.preview+(selected?' الأقسام أدناه للنسخة '+selected.version+' المختارة في مشروعك.':'');
  const now=shown.draft?'في الاستوديو: مجسّم المصمم لمسودة النسخة '+shown.version+'، قبل الاعتماد.':'في الاستوديو: النسخة '+shown.version+' المعتمدة.';
  if(!selected||selected.id===shown.revision)return now+' الأقسام أدناه لهذه النسخة.';
  return now+' الأقسام أدناه للنسخة '+selected.version+' المختارة في مشروعك ('+(selected.approved?'معتمدة تخطيطيًا':'مسودة')+').';
}

const $=id=>document.getElementById(id);
const A=()=>window.ACS||(window.ACS={});
const el=(tag,text,parent,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;parent?.append(n);return n;};
const phone=()=>innerWidth<=820;
const find=([key,up])=>{const n=key.startsWith('.')?document.querySelector('#designWorkspace '+key):$(key);return up?n?.closest(up):n;};

// studio(): the member's studio (ui/member-studio.mjs memberStudio), read when it is used.
export function createMemberPanel(studio){
  let panel=null,tab=null,moved=[],sections={},stepWatch=null,followed=null,drawn='',photoKey='',photoBar=null,onConfig,scale=1,chosen=false;
  const bridge=()=>studio()?.workspace||null;
  const view=()=>bridge()?.view?.()||null;
  const shownView=()=>{const s=studio()?.inspect?.();return s?.open?{edited:s.edited,revision:s.revision,version:s.version,draft:s.draft,designer:s.designer,preview:s.preview}:null;};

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
    for(const [key,title] of SECTIONS){
      const box=el('details',null,panel,'mp-sec');box.dataset.sec=key;box.id='mpSec-'+key;box.setAttribute('name','acsMember');
      const summary=el('summary',null,box);el('span',title,summary,'mp-title');
      const badge=el('span','',summary,'mp-badge');badge.id='mpBadge-'+key;
      sections[key]={box,body:el('div',null,box,'mp-body'),badge};
    }
    const versions=sections.versions.body;
    el('ul',null,versions,'mp-versions').id='mpVersions';
    el('p','مجسّم المسودة وملفاتها يُتاحان بعد اعتمادها؛ ومسودة المصمم تُعرض هنا بمجسّم المصمم قبل الاعتماد.',versions,'note');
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
    stepWatch?.disconnect();stepWatch=null;
    const card=$('cwEditPreview');if(card)card.hidden=!card.childElementCount;
    for(const [node,mark] of moved.reverse())if(mark.parentNode)mark.replaceWith(node);
    moved=[];followed=null;drawn='';chosen=false;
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
    const key=JSON.stringify([rows,shown,!!v?.busy,!!v?.pending]);
    if(key!==drawn){drawn=key;draw(rows,selected,shown,v);}
    const issues=[...($('cwIssues')?.children||[])];
    const fix=issues.filter(li=>li.dataset.severity==='fix').length,info=issues.filter(li=>li.dataset.severity==='info').length;
    sections.review.badge.textContent=[fix?'يحتاج إصلاحًا: '+fix:'',info?'للعلم: '+info:''].filter(Boolean).join(' · ');
    const extra=$('mpModelFile');if(extra)extra.disabled=!!v?.busy||!selected?.approved;
    if(!selected?.approved)followed=null;
    if(shown&&selected?.approved&&!v?.busy&&!v?.pending&&!(shown.revision===selected.id&&!shown.draft)&&followed!==selected.id){
      followed=selected.id;setTimeout(()=>{if(studio()?.inspect?.().open)bridge()?.open?.(selected.id);},0);
    }
    const card=$('cwEditPreview');
    if(card)card.hidden=!card.childElementCount||!data?.edit_preview||!!(shown?.edited&&shown.revision===selected?.id);
    if(shown?.edited||shown?.revision!==selected?.id){
      sections.photo.box.open=false;sections.photo.box.hidden=true;
      if(photoBar){photoBar.bar?.remove();photoBar=null;photoKey='';const g=view()?.renders;if(g)g.onConfig=onConfig;}
    }else {sections.photo.box.hidden=false;if(sections.photo.box.open)photoSync();}
  }
  function draw(rows,selected,shown,v){
    $('mpShown').textContent=studioLine(shown,selected);
    const list=$('mpVersions');list.replaceChildren();
    for(const row of rows){
      const li=el('li',null,list,'mp-version');li.dataset.revision=row.id;
      if(row.selected)li.setAttribute('aria-current','true');
      const words=el('div',null,li,'mp-version-words');el('strong',row.short,words);if(row.more)el('span',row.more,words,'mp-version-more');
      if(row.action==='shown'||row.action==='selected'){el('span',ACTION_TEXT[row.action],li,'mp-now');continue;}
      const action=ACTION_TEXT[row.action];
      const go=el('button',action,li,row.action==='review'?'':'cw-primary');go.type='button';
      go.setAttribute('aria-label',action+': النسخة '+row.version);go.disabled=!!v?.busy;
      go.addEventListener('click',()=>{followed=row.id;bridge()?.open?.(row.id);});
    }
    sections.versions.badge.textContent=rows.length?'عددها '+rows.length:'';
    sections.approve.badge.textContent=selected?(selected.approved?'معتمدة تخطيطيًا':'مسودة'):'';
    sections.edit.badge.textContent=v?.pending?'مهمة جارية':'';
    const draft=!!selected&&!selected.approved;
    sections.files.badge.textContent=draft?'بعد الاعتماد':'';
    sections.files.box.classList.toggle('mp-locked',draft);
    $('mpDraftFiles').hidden=!draft;
    $('mpDraftFiles').textContent=draft?'النسخة '+selected.version+' مسودة: لا ملفات معتمدة لها قبل اعتمادها.':'';
  }
  // «صورة واقعية»: ui/photoreal.mjs on the studio's own view, opened with its section (it asks
  // the service only then), for the model shown: the approved file's, or the designer's draft.
  function photoSync(){
    const shown=shownView(),v=view(),host=$('mpPhoto');if(!shown||!host||shown.edited||shown.revision!==v?.state?.revision_id)return;
    const source=shown.designer?'designer':'approved',key=source+':'+shown.revision;
    if(key===photoKey&&photoBar?.bar?.isConnected)return;
    photoKey=key;
    host.acsStill=(ratio,read)=>A().studioStill?.(ratio,read)??null;
    host.acsCutaway=()=>['cutaway','top'].includes(A().guestViewState?.()?.mode);
    host.acsExterior=()=>A().guestView?.('exterior');
    host.acsCanvas=document.querySelector('#app canvas');
    host.acsBoard=typeof A().openPresentationBoard==='function'?options=>A().openPresentationBoard({
      ...options,fromDrawing:!!v.state?.plan_source,project:$('cwProject')?.selectedOptions?.[0]?.dataset?.name,
      current:()=>photoKey===key&&shownView()?.revision===shown.revision&&!shownView()?.edited
        &&view()?.projectId===v.projectId&&view()?.state?.revision_id===shown.revision
    }):null;
    if(v?.renders&&!photoBar)onConfig=v.renders.onConfig;
    photoBar=attachPhotoreal(host,{projectId:()=>view()?.projectId||'',revisionId:shown.revision,source,gallery:v?.renders||null});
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
