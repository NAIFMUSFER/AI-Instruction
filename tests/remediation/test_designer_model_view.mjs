import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {decodeBase64,designerCameraLabel,roofCutFloor} from '../../public/app/ui/approved-viewer.mjs';
// Audit TC-06: the design-status helpers are imported, not cut out of the page's source.
import {DESIGN_NOTE,designDoneText,designOrigin} from '../../public/app/ui/design-status.mjs';

// Live 2026-11-28: the owner approved the designer's warehouse and «عرض المجسّم
// ثلاثي الأبعاد» failed: its racks and fittings are in the designer's own form,
// so ACS cannot build its approved 3D yet. The page now shows the designer's own
// model (model.glb) for a designer version instead, with Arabic camera names.

// The designer's camera names, as the warehouse session wrote them.
const names=['CAM_01_Top_RoofHidden','CAM_02_Forklift_Driver_Aisle_A06_A07','CAM_03_Receiving_Dock_R03',
  'CAM_04_Overhead_Crane_Area','CAM_05_Exterior_SouthWest','CAM_06_Shipping_Dock_S05',''];
assert.deepEqual(names.map((name,index)=>designerCameraLabel(name,index)),
  ['من أعلى','داخل الممر','رصيف الاستلام','الرافعة الجسرية','من الخارج','رصيف الشحن','لقطة 7']);
// Cameras the designer names in Arabic, as its prompt now asks, keep their name.
assert.deepEqual(['CAM 01 من أعلى','CAM_03_المجلس','cam-4-الصالة الرئيسية'].map((name,index)=>designerCameraLabel(name,index)),
  ['من أعلى','المجلس','الصالة الرئيسية']);
console.log('PASS: the designer cameras get Arabic names, and an unknown one a number');

// The «عرض المجسّم» handler of the shipped page.
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
// The page's own words for a refusal: the back end's reason where it is written in Arabic.
const wordsAt=source.indexOf('const hasArabic='),wordsEnd=source.indexOf('\nfunction setBusy(',wordsAt);
assert.ok(wordsAt>0&&wordsEnd>wordsAt,'the page\'s refusal words are found');
const fileReason=vm.runInNewContext(source.slice(wordsAt,wordsEnd)+'\nfileReason');
const start=source.indexOf("$('cwShow3D').addEventListener('click',()=>run(async()=>{");
const end=source.indexOf('}));',start);
assert.ok(start>0&&end>start,'the 3D button handler is found');
const body=source.slice(start+"$('cwShow3D').addEventListener('click',()=>run(async()=>{".length,end);
// Audit 2026-11-29 (UX3D-01): a designer version opens the designer's own model
// (walking, AR/VR, floors, roof, cameras) first; the approved model is one press
// away. An edited designer version keeps the approved 3D first, and falls back to
// the designer's model marked as from before the edits.
// Owner 2026-12-17 (one engine): where the studio runs on the page (ui/member-studio.mjs,
// studio true), the approved version opens there first, a designer version too; the order above
// holds where it cannot (studio false).
async function press({error,origin,studio=false,canPreview=true,approved=true}){
  const drafts=[],shown=[],exported=[],said=[],complete={hidden:true},focused=[];
  const context=vm.createContext({state:{revision_id:'R1'},ownDraft:()=>!origin?.direct,memberStudio:{ready:async()=>studio},
    stepsDone:()=>[true,true,true,approved],showDraft:async id=>{drafts.push(id);},
    exportFile:async(format,display)=>{exported.push(display);if(error)throw error;},designOrigin:()=>origin,
    designerInStudio:async(id,o)=>{if(canPreview)shown.push(['studio',id,o.direct]);return canPreview;},
    showDesignerModel3D:async(id,o)=>{shown.push([id,o?.direct??null]);},
    // Final a11y audit FX-08: once the model shows, the focus goes on to it.
    focusViewer:button=>focused.push(button),
    $:id=>id==='cwCompleteOpenings'?complete:null,status:text=>said.push(text)});
  const handler=vm.runInContext('(async()=>{'+body+'})',context);
  let thrown=null;try{await handler();}catch(e){thrown=e;}
  return {drafts,shown,thrown,exported:exported.length,displays:exported,said,complete:!complete.hidden,focused:focused.length};
}
{
  const direct=await press({error:null,origin:{job:'job-1',direct:true,version:3}});
  assert.deepEqual([direct.shown,direct.exported,direct.thrown],[[['job-1',true]],0,null],'a designer version opens the designer model first');
  assert.equal(direct.focused,1,'the focus goes on to the model once it shows (FX-08)');
  console.log('PASS: a designer version opens the designer model (walk, AR/VR) first');
  // Owner 2026-12-24: a draft opens from its own saved plan; its approved file is not asked for.
  const own=await press({error:null,origin:null,studio:true,approved:false});
  assert.deepEqual([own.drafts,own.shown,own.displays,own.thrown],[['R1'],[],[],null],'a draft opens from its own saved plan');
  const directDraft={error:null,origin:{job:'job-1',direct:true,version:3},approved:false};
  assert.deepEqual((await press(directDraft)).shown,[['studio','job-1',true]],'a direct designer draft opens without approval');
  const draftFallback=await press({...directDraft,canPreview:false});
  assert.deepEqual([draftFallback.shown,draftFallback.exported],[[['job-1',true]],0],'the direct designer draft falls back to the original file only, never approved artifacts');
  assert.deepEqual(direct.drafts,[],'an approved one from its file');
  const studio=await press({error:null,origin:{job:'job-1',direct:true,version:3},studio:true});
  assert.deepEqual([studio.shown,studio.displays,studio.thrown],[[],['studio'],null],'with the studio, its approved version opens there');
  const plainStudio=await press({error:null,origin:null,studio:true});
  assert.deepEqual([plainStudio.shown,plainStudio.displays],[[],['studio']]);
  const noStudio=await press({error:null,origin:null});
  assert.deepEqual(noStudio.displays,[true],'without it, in the account\'s viewer');
  const downstream=await press({error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},origin:{job:'job-1',direct:true,version:3},studio:true});
  assert.deepEqual([downstream.shown,downstream.thrown],[[['studio','job-1',true]],null],'an approved 3D that cannot be built yet: the designer model');
  const opts={error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},origin:{job:'job-1',direct:false,version:3},studio:true};
  assert.deepEqual((await press(opts)).shown,[['studio','job-1',false]]);
  assert.deepEqual((await press({...opts,canPreview:false})).shown,[['job-1',false]]);
  assert.deepEqual((await press({...opts,error:{code:'APPROVAL_REQUIRED'}})).shown,[]);
  console.log('PASS: with the studio on the page, the approved version opens there; without it, as before');
}
{
  const edited=await press({error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},origin:{job:'job-1',direct:false,version:3}});
  assert.deepEqual([edited.shown,edited.thrown],[[['job-1',false]],null],'an edited version falls back to the designer model, marked as earlier');
  // Owner 2026-11-29: his approved V2 (pool added) showed the designer's older model
  // with no word on why; the one-press way to his own version's 3D is offered.
  assert.equal(edited.complete,true,'«إكمال قيم المجسّم» is offered');
  assert.ok(edited.said.at(-1).includes('إكمال قيم المجسّم')&&edited.said.at(-1).includes('من قبل تعديلاتك'),edited.said.at(-1));
  // Live QA 2026-11-29: a warehouse steps object and clinic furniture were refused too;
  // the owner is told plainly what is completed and what is removed.
  assert.ok(['الأبواب','النوافذ','الأثاث','العناصر','قيم افتراضية معلنة','تُزال العناصر الناقصة التي لا أبعاد لها'].every(w=>edited.said.at(-1).includes(w)),edited.said.at(-1));
  // Third release's check, 26 Dec 2026: a rack that does not fit is refused with the other code; the same press corrects it.
  const invalid=await press({error:{code:'DOWNSTREAM_GEOMETRY_INVALID'},origin:{job:'job-1',direct:false,version:3}});
  assert.deepEqual([invalid.shown,invalid.complete],[[['job-1',false]],true],'a value that does not fit offers it too');
  assert.ok(['الرفوف','محطات العمل'].every(w=>invalid.said.at(-1).includes(w)),invalid.said.at(-1));
  const provenance=await press({error:{code:'DOWNSTREAM_PROVENANCE_NOT_SPECIFIED'},origin:{job:'job-1',direct:false,version:3}});
  assert.deepEqual([provenance.shown,provenance.complete],[[['job-1',false]],false],'a missing identifier does not: the completion cannot give one');
  const builds=await press({error:null,origin:{job:'job-1',direct:false,version:3}});
  assert.deepEqual([builds.shown,builds.exported],[[],1],'an edited version shows its own approved 3D when it builds');
  const plain=await press({error:{code:'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'},origin:null});
  assert.deepEqual([plain.shown,plain.thrown?.code],[[],'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED'],'any other version keeps its error');
  const other=await press({error:{code:'APPROVAL_REQUIRED'},origin:{job:'job-1',direct:false}});
  assert.deepEqual([other.shown,other.thrown?.code],[[],'APPROVAL_REQUIRED'],'other errors are not hidden');
  console.log('PASS: edited versions keep the approved 3D first and other errors are unchanged');
}

// Review 05: the designer's model shown for an edited version (its own 3D cannot be built
// yet) said «from before your edits» only in the status line, which the next message
// replaces. The model itself carries it, with the designer version's number, for as long
// as it is on screen; the designer's own version needs no such line.
{
  const fStart=source.indexOf('function designerModelNote('),fEnd=source.indexOf("// The designer's building.json",fStart);
  assert.ok(fStart>0&&fEnd>fStart,'showDesignerModel3D is found');
  async function show(origin){
    const kids=[],said=[],synced=[],scrolled=[];
    const host={hidden:true,dataset:{},setAttribute(){},prepend(n){kids.unshift(n);},append(n){kids.push(n);},replaceChildren(){kids.length=0;},
      scrollIntoView(options){scrolled.push(options);}};
    const nodes={cwViewer:host,cwShow3D:{hidden:false},cwShowApproved3D:{hidden:true}};
    const ctx=vm.createContext({state:{revision_id:'R5',history:[{revision_id:'R5',state:'APPROVED',version:5}]},revisionEpoch:0,viewerEpoch:0,activeStep:4,viewerDispose:null,
      viewerRoute:async()=>{},designerBuilding:async()=>null,clearViewer:()=>host.replaceChildren(),$:id=>nodes[id]||null,
      api:async body=>body.action==='designer_files'?{files:[{filename:'model.glb',file_id:'f1',size_bytes:10}]}:{data_base64:''},
      designerFile:async()=>({data_base64:''}),designerFileName:()=>'still.png',fileWord:()=>'لقطة',fileProject:()=>'p',bytes64:()=>new Uint8Array(0),
      showDesignerModel:async()=>()=>{},photoreal:()=>{},showViewerFallback:()=>{},status:text=>said.push(text),scrollMotion:()=>'smooth',
      syncApproval:()=>synced.push(host.dataset.designerModel),
      el:(tag,text,parent,cls)=>{const n={tag,textContent:text,className:cls||'',dataset:{},attrs:{},setAttribute(k,v){this.attrs[k]=v;}};if(parent)parent.append(n);return n;},
      Promise,Math,Number,Array});
    vm.runInContext(source.slice(fStart,fEnd)+';globalThis.show=showDesignerModel3D;',ctx);
    await ctx.show('job-1',origin);
    return {captions:kids.filter(n=>/\bcw-model-origin\b/.test(n.className)),said,synced,scrolled,host};
  }
  // Review 2026-12-09: «عرض المجسّم هنا» on a draft left the page at step 4's lock note with
  // the model below the fold. The model is marked shown, step 4's note is refreshed, and the
  // model is brought into view.
  {
    const shown=await show({job:'job-1',direct:true,version:5});
    assert.equal(shown.host.dataset.designerModel,'shown','the viewer records that the designer model is on it');
    assert.deepEqual(shown.synced,['shown'],'step 4 is refreshed once the model shows');
    assert.equal(shown.scrolled.length,1,'the model is brought into view');
    assert.equal(shown.scrolled[0].block,'start');
    console.log('PASS: the designer model is brought into view and step 4 is refreshed');
  }
  const earlier=await show({job:'job-1',direct:false,version:3});
  assert.equal(earlier.captions.length,1,'the earlier model is captioned on the viewer');
  assert.equal(earlier.captions[0].textContent,'مجسّم المصمم من النسخة 3، قبل تعديلاتك، فلا تعكسها.');
  assert.deepEqual([earlier.captions[0].dataset.modelOrigin,earlier.captions[0].attrs.role],['designer','note']);
  assert.ok(earlier.said.at(-1).includes('من النسخة 3'),'and the status line says it too');
  const unnumbered=await show({job:'job-1',direct:false,version:null});
  assert.equal(unnumbered.captions[0]?.textContent,'مجسّم المصمم من نسخة المصمم الأصلية، قبل تعديلاتك، فلا تعكسها.');
  // Audit UX3D-11: the designer's own version is captioned too, for as long as its model is on
  // screen: shown for viewing only, the approved plan being the reference (not a warning).
  const own=(await show({job:'job-1',direct:true,version:5})).captions;
  assert.equal(own.length,1,'the designer version itself is captioned on the viewer');
  assert.equal(own[0].textContent,'مجسّم المصمم · للعرض فقط؛ المرجع هو المخطط المعتمد.');
  assert.ok(/\bcw-muted\b/.test(own[0].className)&&!/cw-warning/.test(own[0].className),own[0].className);
  assert.deepEqual([own[0].dataset.modelOrigin,own[0].attrs.role],['designer','note']);
  console.log('PASS: the designer model is captioned on the viewer: its own version for viewing only, an edited version with its version');
}

// Review 2026-12-09: with the designer's model on screen for a draft, step 4 said
// «مجسّمها وملفاتها مقفلة», which read as if the model shown were blocked. It now says the
// designer's model is shown below and that ACS's model and files follow approval.
{
  const fStart=source.indexOf('function approvedOffer(){'),fEnd=source.indexOf('\nfunction graderVerdict(',fStart);
  assert.ok(fStart>0&&fEnd>fStart,'approvedOffer is found');
  const offer=({viewer,history,revision='R2',head='R2',baseline})=>{
    const ctx=vm.createContext({state:{revision_id:revision,head,baseline,history},packet:{},
      loadedRevisionSelected:()=>true,designOrigin:()=>null,ownDraft:()=>true,$:id=>id==='cwViewer'?viewer:null,Array,Number});
    return JSON.parse(JSON.stringify(vm.runInContext('('+source.slice(fStart,fEnd)+')',ctx)()));
  };
  const both=[{revision_id:'R1',version:1,state:'APPROVED'},{revision_id:'R2',version:2,state:'DRAFT'}];
  const shown=offer({viewer:{dataset:{designerModel:'shown',revision:'R2'}},history:both});
  assert.ok(shown.note.startsWith('مجسّم المصمم معروض أدناه'),shown.note);
  assert.ok(shown.note.includes('(النسخة 2)')&&shown.note.includes('والنسخة 1 المعتمدة جاهزة'),shown.note);
  assert.ok(!shown.note.includes('مقفلة'),'the note does not call the model on screen locked');
  assert.equal(shown.button,'افتح النسخة 1 المعتمدة');
  const alone=offer({viewer:{dataset:{designerModel:'shown',revision:'R2'}},history:[both[1]]});
  assert.ok(alone.note.endsWith('تُتاح بعد اعتمادها.')&&!alone.button,alone.note);
  const other=offer({viewer:{dataset:{designerModel:'shown',revision:'R9'}},history:both});
  assert.ok(other.note.includes('مقفلة'),'a model of another version does not change the draft note');
  const none=offer({viewer:{dataset:{}},history:both});
  assert.ok(none.note.includes('مقفلة'),'with no designer model on screen the note is as before');
  console.log('PASS: step 4 says the designer model is shown below, not locked, while it is on screen');
}

// Review 2026-12-09: on V2 (V1's pool edited) the files card said «ما سلّمه المصمم لهذه
// النسخة» above V1's files. The heading and its first line name the version they came from.
{
  const fStart=source.indexOf('async function renderDesignFiles('),fEnd=source.indexOf('\n// Owner 2026-12-01',fStart);
  assert.ok(fStart>0&&fEnd>fStart,'renderDesignFiles is found');
  async function card(origin){
    const node=()=>({hidden:false,dataset:{},textContent:'',kids:[],replaceChildren(){this.kids.length=0;},append(n){this.kids.push(n);},querySelector:()=>null});
    const nodes={cwDesignFiles:node(),cwDesignFileList:node(),cwDesignFilesTitle:node(),cwDesignFilesWhat:node(),cwDesignReimport:node()};
    const ctx=vm.createContext({$:id=>nodes[id]||null,designOrigin:()=>origin,closeReport:()=>{},
      memberStudio:{sync(){}},fileReason,api:async()=>({files:[]}),designNotices:()=>[],fileButtons:()=>{},reimportButton:()=>{},sectionsNote:()=>{},designImageName:()=>null,
      beforeEdits:o=>'من النسخة '+o.version+'، قبل تعديلاتك.',
      el:(tag,text,parent,cls)=>{const n={tag,textContent:text,className:cls||''};parent?.append(n);return n;}});
    await vm.runInContext('('+source.slice(fStart,fEnd)+')',ctx)({});
    return {title:nodes.cwDesignFilesTitle.textContent,what:nodes.cwDesignFilesWhat.textContent,
      origin:nodes.cwDesignFileList.kids.filter(n=>/cw-design-files-origin/.test(n.className)).map(n=>n.textContent)};
  }
  const own=await card({job:'job-1',direct:true,version:1});
  assert.deepEqual(own,{title:'ملفات التصميم',what:'ما سلّمه المصمم لهذه النسخة كما هو',origin:[]});
  const edited=await card({job:'job-1',direct:false,version:1});
  assert.equal(edited.title,'مخرجات المصمم السابقة · النسخة 1');
  assert.equal(edited.what,'ما سلّمه المصمم للنسخة 1 كما هو، قبل تعديلاتك');
  assert.deepEqual(edited.origin,['هذه ملفات المصمم من النسخة 1، قبل تعديلاتك.']);
  assert.ok(!edited.what.includes('لهذه النسخة'),'an edited version is not told the files are its own');
  const unnumbered=await card({job:'job-1',direct:false,version:null});
  assert.equal(unnumbered.what,'ما سلّمه المصمم لنسخته الأصلية كما هو، قبل تعديلاتك');
  assert.equal(unnumbered.title,'مخرجات المصمم السابقة');
  console.log('PASS: an edited version\'s files card names the designer version the files came from');
}

// A booklet belongs to the original job, even when the card is opened
// from an edited revision. A reply after another selection must not download.
{
  const start=source.indexOf('async function saveBooklet('),end=source.indexOf('\nfunction fileButtons(',start);
  assert.ok(start>0&&end>start);
  async function attempt(change,reply={},refusal=null){
    const origin={job:'job-1',direct:false,version:1},more={open:false};
    const button={isConnected:true,disabled:false,textContent:'PDF',setAttribute(){},removeAttribute(){}};
    const notices=[],downloads=[];
    let selected='P',session='user|P';
    const ctx=vm.createContext({
      fileReason,state:{},projectId:'P',designerScope:session,revisionEpoch:5,loadedRevisionSelected:()=>true,
      currentDesignerScope:()=>session,designOrigin:()=>origin,$:()=>({value:selected}),conceptFiles:async()=>true,
      api:async body=>{
        assert.equal(body.job_id,'job-1');assert.equal(body.action,'designer_booklet');
        assert.equal(button.disabled,true);
        if(change==='revision')ctx.revisionEpoch++;
        if(change==='account')session='another|P';
        if(change==='project')selected='Q';
        if(change==='job')origin.job='job-2';
        if(refusal)throw refusal;
        return {ok:true,name:'booklet.pdf',data_base64:'%PDF-1.7\n%%EOF',...reply};
      },
      bytes64:value=>new TextEncoder().encode(value),TextDecoder,fileProject:()=>selected,
      designerFileName:({name,version,project})=>project+'-V'+version+'-'+name,
      download:(bytes,name,type)=>downloads.push([name,type]),status:message=>notices.push(message),
      beforeEdits:o=>'من النسخة '+o.version+'، قبل تعديلاتك.'
    });
    await vm.runInContext('('+source.slice(start,end)+')',ctx)(button,more,origin.job,origin);
    assert.equal(button.disabled,false);assert.equal(button.textContent,'PDF');
    return {notices,downloads,open:more.open};
  }
  const ok=await attempt(null);
  assert.deepEqual(ok.downloads,[['P-V1-booklet.pdf','application/pdf']]);
  assert.match(ok.notices[0],/من النسخة 1، قبل تعديلاتك/);
  for(const change of ['revision','project','account','job']){
    assert.deepEqual(await attempt(change),{notices:[],downloads:[],open:false},change);
  }
  for(const bad of [{name:'plans.pdf'},{job_id:'other'},{data_base64:'%PDF-1.7'},{ok:false}]){
    const result=await attempt(null,bad);
    assert.deepEqual(result.downloads,[]);assert.equal(result.open,true);assert.match(result.notices[0],/^تعذّر إعداد الكتيّب الآن\. .*ملفات للمهندس/);
  }
  // integration#3: the back end's own reason, then what he can do
  const busy=await attempt(null,{},Object.assign(new Error('يجري تجهيز كتيّب آخر. أعد المحاولة بعد قليل.'),{code:'STORE_UNAVAILABLE',status:503}));
  assert.match(busy.notices[0],/^يجري تجهيز كتيّب آخر\. أعد المحاولة بعد قليل\. .*«ملفات للمهندس»/);
  // a refusal without words (an older back end) is ours to name, not «تعذّر إكمال العملية»
  const wordless=await attempt(null,{},Object.assign(new Error('تعذّر إكمال العملية. حاول مجددًا.'),{code:'UNKNOWN_ACTION',status:400,unsaid:true}));
  assert.match(wordless.notices[0],/^تعذّر إعداد الكتيّب الآن\. .*«ملفات للمهندس»/);
  console.log('PASS: delayed, incomplete or wrong-job booklets never download');
}

// Audit V-02: when the files could not be fetched the card said «حاول لاحقًا» with nothing to
// press. It offers «إعادة المحاولة», which asks again; the files then show.
{
  const fStart=source.indexOf('async function renderDesignFiles('),fEnd=source.indexOf('\n// Owner 2026-12-01',fStart);
  const node=()=>({hidden:false,dataset:{},textContent:'',kids:[],replaceChildren(){this.kids.length=0;},append(n){this.kids.push(n);},querySelector:()=>null});
  const nodes={cwDesignFiles:node(),cwDesignFileList:node(),cwDesignFilesTitle:node(),cwDesignFilesWhat:node(),cwDesignReimport:node(),cwDesignHeed:node()};
  let asks=0,refusal=new Error('503'),notices=[],counted=0;const shown=[],sections=[];
  const ctx=vm.createContext({$:id=>nodes[id]||null,designOrigin:()=>({job:'job-1',direct:true,version:1}),closeReport:()=>{},
    api:async()=>{asks++;if(refusal)throw refusal;return {files:[{filename:'plans.pdf'}]};},designNotices:()=>notices,fileReason,memberStudio:{sync(){counted++;}},
    fileButtons:(list,job,files)=>shown.push(...files.map(f=>f.filename)),reimportButton:()=>{},beforeEdits:()=>'',
    // Final audit P2-4: step 4's sections line is reset first and set again from the files shown.
    sectionsNote:designed=>sections.push(designed),designImageName:name=>/^section_/.test(name)?'مقطع A':null,
    el:(tag,text,parent,cls)=>{const n={tag,textContent:text,className:cls||'',dataset:{},setAttribute(){},append(){}};parent?.append(n);return n;}});
  const render=vm.runInContext('('+source.slice(fStart,fEnd)+')',ctx);
  await render({});
  const list=nodes.cwDesignFileList.kids;
  const retry=list.find(n=>n.tag==='button');
  assert.ok(retry,'a retry button is offered: '+JSON.stringify(list.map(n=>n.textContent)));
  assert.equal(retry.textContent,'إعادة المحاولة');
  assert.equal(retry.type,'button');
  assert.equal(list.find(n=>n.tag==='p').textContent,'تعذّر جلب ملفات التصميم الآن. ملفاتك محفوظة؛ اضغط «إعادة المحاولة».','the line says the files are kept');
  refusal=null;retry.onclick();
  assert.equal(retry.disabled,true,'one press asks once');
  await new Promise(r=>setTimeout(r,0));await new Promise(r=>setTimeout(r,0));
  assert.equal(asks,2,'the press asks again');
  assert.deepEqual(shown,['plans.pdf'],'the files show after the retry');
  assert.equal(sections.at(-1),false,'plans.pdf is no section: step 4 does not point to the designer files for one');
  assert.ok(!nodes.cwDesignFileList.kids.some(n=>n.tag==='button'&&n.textContent==='إعادة المحاولة'),'the retry button goes with the error');
  // integration#3: the back end said why; the card says it too
  refusal=Object.assign(new Error('نعيد رسم ملفات النسخة المحفوظة دون تكلفة. افتح الملفات بعد قليل'),{code:'STORE_UNAVAILABLE'});await render({});
  assert.equal(nodes.cwDesignFileList.kids.find(n=>n.tag==='p').textContent,'نعيد رسم ملفات النسخة المحفوظة دون تكلفة. افتح الملفات بعد قليل. ملفاتك محفوظة؛ اضغط «إعادة المحاولة».');
  // files that are not there: the reason alone, with no promise and no button that cannot help
  refusal=Object.assign(new Error('لا توجد ملفات تصميم لهذه المهمة.'),{code:'REVISION_NOT_FOUND'});await render({});
  assert.deepEqual(nodes.cwDesignFileList.kids.map(n=>[n.tag,n.textContent]),[['p','لا توجد ملفات تصميم لهذه المهمة.']]);
  // page_ui4#0: the warnings before approval stand in their own place, which the studio moves to «الاعتماد»,
  // and leave it with the design
  refusal=null;notices=['غرفة بلا نافذة'];const before=counted;await render({});
  const warned=nodes.cwDesignHeed.kids;
  assert.deepEqual(warned.map(n=>[n.id,n.className]),[['cwDesignNotices','cw-warning cw-design-notices']]);
  assert.equal(counted,before+1,'the studio is told to count them');
  notices=[];await render({});assert.equal(nodes.cwDesignHeed.kids.length,0,'none for a design without warnings');
  console.log('PASS: the designer files card offers a retry when the files could not be fetched (V-02)');
}

// Audit 2026-11-29 (UXAD-01): any edit or restore of a designer version dropped
// its paid files and model. The link follows parent_id to the nearest designer version.
{
  const note=job=>'تصميم ACS Designer · task:'+job;
  const J1='11111111-1111-4111-8111-111111111111',J2='22222222-2222-4222-8222-222222222222';
  const history=[{revision_id:'R1',version:1,parent_id:null,note:note(J1)},{revision_id:'R2',version:2,parent_id:'R1',note:'تعديل'},
    {revision_id:'R3',version:3,parent_id:'R2',note:'استعادة'},{revision_id:'R4',version:4,parent_id:'R3',note:note(J2)},
    {revision_id:'R5',version:5,parent_id:'R4',note:'قفل'},{revision_id:'Q1',version:1,parent_id:null,note:'توليد سريع'}];
  const at=rid=>designOrigin({revision_id:rid,history});
  assert.deepEqual(at('R1'),{job:J1,direct:true,version:1});
  assert.deepEqual(at('R3'),{job:J1,direct:false,version:1},'an edit and a restore keep the designer files of V1');
  assert.deepEqual(at('R5'),{job:J2,direct:false,version:4},'the nearest designer version wins');
  assert.equal(at('Q1'),null,'a version with no designer ancestor has none');
  const loop=[{revision_id:'A',parent_id:'B',note:''},{revision_id:'B',parent_id:'A',note:''}];
  assert.equal(designOrigin({revision_id:'A',history:loop}),null,'a broken history ends');
  console.log('PASS: an edited or restored designer version keeps the designer files and model, marked as earlier');
}

// Audit 2026-11-29 (PERF-01): the 14.8 MB warehouse model froze the page for
// 3.9 s in Uint8Array.from over atob. The decoder is a plain loop (or the
// browser's own), with the same bytes.
{
  const src=new Uint8Array(70000);for(let i=0;i<src.length;i++)src[i]=(i*131+7)&255;
  const b64=Buffer.from(src).toString('base64');
  assert.deepEqual(Buffer.from(decodeBase64(b64)),Buffer.from(src));
  assert.equal(decodeBase64('').length,0);
  const source2=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8')+fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
  assert.ok(!/Uint8Array\.from\(atob/.test(source2),'no slow decoder is left on the model path');
  console.log('PASS: model bytes decode with the fast decoder, byte for byte');
}

// QA 2026-11-29 (iPhone): the design files read «صورة plan_L0», «صورة view_1», and
// the heartbeat «مضت 6 دقيقة». The renders are named by what they show, and the
// minutes are counted in Arabic.
{
  const {designImageName,isEngineerFile,imageRank}=await import('../../public/app/core/plan-labels.mjs');
  assert.deepEqual(['plan_L0.png','section_1.png','view_2.png','variant_2.png','mystery.png'].map(imageRank),[0,1,2,3,4]);
  assert.deepEqual(['plan_L0.png','plan_L1.png','plan_B1.png','plan_ROOF.png','view_1.png','view_3.png','variant_plan_L0.png','variant_2.png','section_A.png','elevation_N.png','mystery.png'].map(designImageName),
    ['مخطط الدور الأرضي (صورة)','مخطط الدور الأول (صورة)','مخطط القبو (صورة)','مخطط السطح (صورة)','منظور 1','منظور 3','بديل: مخطط الدور الأرضي (صورة)','بديل 2','مقطع A','الواجهة الشمالية',null]);
  assert.deepEqual(['program.json','building.json','report.md','plans.pdf'].map(isEngineerFile),[true,true,false,false],'the JSON files are for the engineer view');
  // The minutes' Arabic agreement has one source, minutesText (test_designer_progress_words.mjs).
  assert.ok(source.includes('export function minutesText(')&&!source.includes('function minutesPassed('),'one minutes helper');
  console.log('PASS: the designer\'s renders are named by what they show, JSON is for the engineer, minutes have one Arabic wording');
}

// QA 2026-11-29: ids and English reached a homeowner in findings, suggestions and
// version names. Outside the engineer view they read as rooms and plain Arabic.
{
  const {roleName}=await import('../../public/app/core/plan-labels.mjs');
  const tStart=source.indexOf('const LOCK_TARGETS='),tEnd=source.indexOf('\nfunction renderVersions(',tStart);
  assert.ok(tStart>0&&tEnd>tStart,'the owner text helpers are found');
  let engineer=false;
  const names={'residential_2/residential_2_apartment_1_bedroom_1':'غرفة نوم ١ - الشقة ١ – الدور الأول','/bath-small-1':'حمام صغير – الدور الأرضي','ground/a':'المجلس – الدور الأرضي'};
  const ctx=vm.createContext({String,Object,roleName,hasArabic:t=>/[؀-ۿ]/.test(t),engineerIds:()=>engineer,
    roomName:(template,id)=>names[(template||'')+'/'+id]||'فراغ',
    packet:{projections:[{primitives:[{source:{template:'ground',room_id:'bath-small-1'}}]}]}});
  vm.runInContext(source.slice(tStart,tEnd)+';globalThis.text={ownerText,revisionNote};',ctx);
  const {ownerText,revisionNote}=ctx.text;
  const finding='ملاحظة استشارية لا تمنع الاعتماد: [residential_2/residential_2_apartment_1_bedroom_1] مدخل الشقة apartment_1 يفتح على ممر مشترك.';
  assert.equal(ownerText(finding),'ملاحظة استشارية لا تمنع الاعتماد: غرفة نوم ١ - الشقة ١ – الدور الأول: مدخل الشقة 1 يفتح على ممر مشترك.');
  assert.equal(ownerText('bath-small-1: أضيف باب S للوصول.'),'حمام صغير – الدور الأرضي: أضيف باب في الجدار الجنوبي للوصول.');
  assert.equal(ownerText('افترضنا ارتفاع الدور 3.2 م (see program.json).'),'افترضنا ارتفاع الدور 3.2 م.');
  assert.equal(ownerText('أضيفت maid_room بجوار المطبخ'),'أضيفت غرفة خادمة بجوار المطبخ');
  assert.equal(revisionNote('أضف مسبحًا\nمعرّف متابعة التعديل: task:6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0'),'أضف مسبحًا');
  assert.equal(revisionNote('lock whole element docks/dock-1 from connected design review'),'قفل رصيف في التصميم');
  assert.equal(revisionNote('unlock properties edge,offset doors/d-1 from connected design review'),'إلغاء قفل باب في التصميم');
  assert.equal(revisionNote('إزالة العنصر plant-1 من ground/a'),'إزالة عنصر من المجلس – الدور الأرضي');
  assert.equal(revisionNote('Some English engine note'),'تعديل محفوظ');
  // Live 2026-12-07: «V1 · مسودة · تصميم ACS Designer» reads in Arabic; the stored marker is unchanged.
  assert.equal(revisionNote('تصميم ACS Designer · task:6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0'),'تصميم المصمّم الذكي');
  assert.equal(revisionNote('تصميم ACS Designer · إعادة استيراد · reimport:6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0'),
    'تصميم المصمّم الذكي · إعادة استيراد','a re-import says so, without its marker');
  engineer=true;
  assert.equal(revisionNote('تصميم ACS Designer · task:6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0'),'تصميم ACS Designer','the engineer reads the note as stored');
  assert.equal(ownerText(finding),finding,'the engineer view keeps the text as written');
  assert.equal(revisionNote('lock whole element docks/dock-1 from connected design review'),'lock whole element docks/dock-1 from connected design review');
  console.log('PASS: findings, suggestions and version names read as rooms and Arabic outside the engineer view');
}

// Live QA 2026-11-30 (A4-2): with the engineer view off the warehouse's design
// assumptions read «وأُزيحت نقاط الإضاءة وفراغ وفراغ»، «…/x3 وفراغ/فراغ»،
// «لاتصال anteroom-فراغ» and «z=30.0»: every id that was not a room became the
// room placeholder «فراغ». An element reads as its kind (of its room), a designer
// key as what it is, two rooms joined by a hyphen as the two rooms, and a
// coordinate in words or not at all.
{
  const {roleName}=await import('../../public/app/core/plan-labels.mjs');
  const tStart=source.indexOf('const LOCK_TARGETS='),tEnd=source.indexOf('\nfunction renderVersions(',tStart);
  const names={'level_0/l0_cold_store':'التخزين المبرّد – الدور الأرضي','/l0_cold_store':'التخزين المبرّد – الدور الأرضي',
    '/l0_anteroom':'الغرفة العازلة – الدور الأرضي','/l0_staging':'منطقة الاستلام والشحن – الدور الأرضي'};
  const element=(collection,id,room)=>({source:{kind:'element',collection,element_id:id,room_id:room,template:'level_0',level_index:0}});
  const packet={projections:[{primitives:['l0_cold_store','l0_anteroom','l0_staging'].map(room_id=>({source:{kind:'space',template:'level_0',room_id}})),
    source_map:[element('doors','d_ante','l0_cold_store'),element('doors','x3','l0_cold_store'),element('lanes','cross_aisle','l0_cold_store'),
      element('points','lt_1','l0_cold_store')]}]};
  let engineer=false;
  const ctx=vm.createContext({roleName,hasArabic:t=>/[؀-ۿ]/.test(t),engineerIds:()=>engineer,packet,
    roomName:(template,id)=>names[(template||'')+'/'+id]||'فراغ'});
  vm.runInContext(source.slice(tStart,tEnd)+';globalThis.text={ownerText};',ctx);
  const {ownerText}=ctx.text;
  const lines=[
    'l0_cold_store: نقص عمقه من الشمال بمقدار 2.6 م (يبدأ الآن من z=30.0)، وأُزيحت نقاط الإضاءة وlabel_at وcross_aisle للحفاظ على مواقعها الوظيفية فوق الرفوف الثابتة.',
    'l0_cold_store/d_ante: قُلّص عرضه إلى 1.4 م ونُقل ليبقى متراكبًا مع l0_anteroom بعد تقليص الحد الشمالي؛ يُنصح بمراجعة هندسية إضافية لاتصال anteroom-cold_store.',
    'l0_cold_store/x3 وsite_works/st_x3: أُزيح السلم الخارجي المرتبط +2.6 م جنوبًا ليطابق موقع الباب الجديد على الحافة الشرقية.',
    'l0_staging: عمّق الامتداد الجنوبي من 9.4 إلى 12 م داخل l0_cold_store مع ثبات الرصيفين؛ أُضيفت نقطتا إضاءة لتغطية المساحة الجديدة.',
    'أُضيفت نقطة lt_1 عند x=12.5 وz=4 على ارتفاع y=3.2، وأُزيل unknown_thing.'];
  const owner=lines.map(ownerText);
  assert.deepEqual(owner,[
    'التخزين المبرّد – الدور الأرضي: نقص عمقه من الشمال بمقدار 2.6 م، وأُزيحت نقاط الإضاءة وموضع اسم الفراغ والممر العرضي للحفاظ على مواقعها الوظيفية فوق الرفوف الثابتة.',
    'باب التخزين المبرّد – الدور الأرضي: قُلّص عرضه إلى 1.4 م ونُقل ليبقى متراكبًا مع الغرفة العازلة – الدور الأرضي بعد تقليص الحد الشمالي؛ يُنصح بمراجعة هندسية إضافية لاتصال الغرفة العازلة – الدور الأرضي والتخزين المبرّد – الدور الأرضي.',
    'باب التخزين المبرّد – الدور الأرضي ودرج أعمال الموقع: أُزيح السلم الخارجي المرتبط +2.6 م جنوبًا ليطابق موقع الباب الجديد على الحافة الشرقية.',
    'منطقة الاستلام والشحن – الدور الأرضي: عمّق الامتداد الجنوبي من 9.4 إلى 12 م داخل التخزين المبرّد – الدور الأرضي مع ثبات الرصيفين؛ أُضيفت نقطتا إضاءة لتغطية المساحة الجديدة.',
    'أُضيفت نقطة عند 12.5 م من الطرف الغربي للمخطط و4 م من الطرف الشمالي للمخطط على ارتفاع 3.2 م فوق الأرضية، وأُزيل عنصر في التصميم.']);
  for(const line of owner){
    assert.doesNotMatch(line,/فراغ وفراغ|وفراغ\/|\/فراغ|-فراغ|[a-z]_[a-z]|[xyz]=\d/,'no placeholder, id or coordinate: '+line);
  }
  engineer=true;
  assert.deepEqual(lines.map(ownerText),lines,'the engineer view keeps the text as written');
  console.log('PASS: the design assumptions name each element by its kind, never the bare «فراغ»');
}

// Live QA 2026-11-30 (A4-3): after «إكمال قيم المجسّم» the status line said
// «…وأُزيلت العناصر الناقصة التي لا أبعاد لها» when nothing was removed. It says
// what the completion did, from the counts the server returned.
{
  const {roleName}=await import('../../public/app/core/plan-labels.mjs');
  const tStart=source.indexOf('const LOCK_TARGETS='),tEnd=source.indexOf('\nfunction renderVersions(',tStart);
  const ctx=vm.createContext({roleName,hasArabic:t=>/[؀-ۿ]/.test(t),engineerIds:()=>false,packet:null,roomName:()=>'فراغ'});
  vm.runInContext(source.slice(tStart,tEnd)+';globalThis.text={completedStatus};',ctx);
  const {completedStatus}=ctx.text;
  const zero={doors:0,windows:0,objects:0,furniture:0};
  const filledOnly=completedStatus({filled:{...zero,doors:48,furniture:74},removed:zero,walled:27});
  assert.equal(filledOnly,'حُفظت نسخة جديدة أُكملت فيها قيم الأبواب والنوافذ والأثاث والعناصر الناقصة بقيم افتراضية معلنة، وأُحيطت فيها الفراغات المغلقة بجدرانها، وكل ذلك مذكور في الافتراضات. راجعها واعتمدها ثم اعرض المجسّم.');
  assert.doesNotMatch(filledOnly,/أُزيلت/,'nothing removed, no removal said');
  assert.equal(completedStatus({filled:zero,removed:{...zero,objects:1},walled:0}),
    'حُفظت نسخة جديدة أُزيلت منها العناصر الناقصة التي لا أبعاد لها، وكل ذلك مذكور في الافتراضات. راجعها واعتمدها ثم اعرض المجسّم.');
  assert.match(completedStatus({filled:{doors:1},removed:{objects:2},walled:3}),/بقيم افتراضية معلنة، أُحيطت فيها الفراغات المغلقة بجدرانها، وأُزيلت منها العناصر الناقصة/);
  assert.equal(source.match(/status\(completedStatus\(data\?\.completed_3d\)\)/g)?.length,1,'the button says it from the returned counts');
  console.log('PASS: «إكمال قيم المجسّم» says a removal only when the completion removed something');
}

// Owner journey 2026-11-30: the designer's model said «المخطط المعتمد هو المرجع» while
// nothing was approved. A draft says it is the draft's model and not approved yet.
{
  const tStart=source.indexOf('function designerModelNote('),tEnd=source.indexOf('const beforeEdits=',tStart);
  assert.ok(tStart>0&&tEnd>tStart,'the note is found');
  const ctx=vm.createContext({});
  vm.runInContext(source.slice(tStart,tEnd)+';globalThis.note=designerModelNote;',ctx);
  const history=[{revision_id:'R1',state:'APPROVED'},{revision_id:'R2',state:'DRAFT'}];
  assert.match(ctx.note({history},'R1'),/المخطط المعتمد هو المرجع/);
  const draft=ctx.note({history},'R2');
  assert.doesNotMatch(draft,/المخطط المعتمد هو المرجع/,'a draft is not called approved');
  assert.match(draft,/^هذا مجسّم المصمم كما سلّمه لهذه المسودة.*لم تُعتمد بعد/);
  assert.match(ctx.note({history:[]},'R9'),/لم تُعتمد بعد/,'unknown: never claims an approval');
  assert.ok(source.includes('status(designerModelNote(state,revisionId)+'),'the viewer says it');
  console.log('PASS: the designer model says whether its version is approved');
}

// Owner journey 2026-11-30: back at step ٢ after a full design, the page showed the
// quick generator's A/B/C cards and nothing said the design had finished.
{
  const ctx={done:designDoneText};
  const task='تصميم ACS Designer · task:6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0';
  const designed={head:'R2',history:[{revision_id:'R1',version:1,note:'توليد سريع',state:'DRAFT'},
    {revision_id:'R2',version:2,note:task,parent_id:'R1',state:'DRAFT'}]};
  assert.equal(ctx.done(designed),'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ في النسخة 2. راجعها واعتمدها في «المراجعة».');
  const approved={head:'R2',history:[designed.history[0],{...designed.history[1],state:'APPROVED'}]};
  assert.equal(ctx.done(approved),'اكتمل التصميم الكامل بالذكاء الاصطناعي وحُفظ في النسخة 2. النسخة معتمدة.');
  const edited={head:'R3',history:[...designed.history,{revision_id:'R3',version:3,note:'تعديل',parent_id:'R2',state:'DRAFT'}]};
  assert.equal(ctx.done(edited),null,'after an edit or another generation, step ٢ is a new step');
  assert.equal(ctx.done({head:'R1',history:designed.history.slice(0,1)}),null,'a quick design keeps step ٢ as it was');
  assert.equal(ctx.done(null),null);
  assert.match(source,/<div id="cwDesignDone" class="cw-card cw-notice" role="status" hidden><h2>التصميم الكامل جاهز<\/h2>/);
  assert.ok(source.includes("syncDesignDone(uploaded);"),'step ٢ says it whenever it opens');
  assert.ok(source.includes("options.hidden=uploaded||!open;"),'the quick cards wait behind their own button');
  console.log('PASS: step ٢ says the full design is finished before offering quick alternatives');
}

// Owner 2026-12-01 («أعد استيراد التصميم»): a design imported again from its stored
// building.json is the designer's own version (its files, its model), said as a
// re-import at step ٢. The page's own DESIGN_NOTE is read from its source.
{
  // The names imported beside it change; DESIGN_NOTE itself must come from design-status.mjs.
  assert.ok(/import \{[^}]*\bDESIGN_NOTE\b[^}]*\} from '\.\/design-status\.mjs';/.test(source),
    'the page uses the same DESIGN_NOTE');
  const ctx={f:{designOrigin,designDoneText}};
  const J='6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0';
  const history=[{revision_id:'R1',version:1,parent_id:null,note:'تصميم ACS Designer · task:'+J,state:'APPROVED'},
    {revision_id:'R2',version:2,parent_id:'R1',note:'تعديل أبعاد وموضع دورات المياه',state:'APPROVED'},
    {revision_id:'R3',version:3,parent_id:'R2',note:'تصميم ACS Designer · إعادة استيراد · reimport:'+J,state:'DRAFT'}];
  assert.deepEqual(ctx.f.designOrigin({revision_id:'R3',history}),{job:J,direct:true,version:3},
    'the re-imported version is the design itself, its files and model current');
  assert.deepEqual(ctx.f.designOrigin({revision_id:'R2',history}),{job:J,direct:false,version:1});
  assert.equal(ctx.f.designDoneText({head:'R3',history}),'أُعيد استيراد التصميم الكامل وحُفظ في النسخة 3. راجعها واعتمدها في «المراجعة».');
  assert.equal(DESIGN_NOTE.exec('تصميم ACS Designer · reimport:'+J),null,'only the server\'s own wording');
  // The button: shown only when the server says the design's building.json is kept, confirmed
  // with the later edits listed, sent with the ids it listed, opening the new version in review.
  assert.ok(source.includes("if(reimport){again.replaceChildren();reimportButton(again,job);}"));
  assert.ok(source.includes("reimport=d.reimport===true;"));
  const rStart=source.indexOf('async function reimportDesign('),rEnd=source.indexOf('\n}\n',rStart);
  const body=source.slice(rStart,rEnd);
  assert.ok(body.includes("' ستُفقد هذه التعديلات اللاحقة من النسخة الجديدة: '+lost"),'the later edits are listed before confirming');
  assert.ok(body.includes("later_edits:later.map(e=>e.revision_id)"),'and confirmed by their ids');
  assert.ok(body.includes("expected_head:plan.head"),'on the head they were listed against');
  assert.ok(body.includes("if(data.unchanged){status(data.message||'لا تغيير.');return;}"),'«لا تغيير» saves nothing');
  assert.ok(body.includes("await refresh(data.head);"),'the new version opens in review');
  console.log('PASS: a re-imported design is the designer\'s own version, and its button lists the later edits first');
}

// Audit UXD-12/UXF-06: a designer account with nothing designed opened step ٢ on the quick
// generator's A/B/C cards, with only a hint pointing back. It now says the design has not
// started and where it starts; opened, the quick generator's cards show as before.
{
  const tStart=source.indexOf('function syncDesignDone('),tEnd=source.indexOf('\n}\n',tStart)+3;
  assert.ok(tStart>0&&tEnd>tStart,'step ٢\'s design card is found');
  const node=()=>({hidden:false,textContent:'',attrs:{},getAttribute(k){return this.attrs[k]??null;}});
  const nodes={cwDesignDone:node(),cwDesignStart:node(),cwGenerationSettings:node(),cwDesignDoneText:node(),cwQuickOptions:node()};
  nodes.cwQuickOptions.attrs['aria-expanded']='false';
  const options=node(),intro=node(),classes=new Set(['cw-designer-first']);
  const root={classList:{contains:c=>classes.has(c)},querySelector:q=>q==='.cw-options'?options:q==='[data-step-panel="2"] .cw-step-intro'?intro:null};
  const ctx=vm.createContext({designDoneText,root,$:id=>nodes[id],state:null,pendingJob:null});
  vm.runInContext(source.slice(tStart,tEnd)+';globalThis.sync=syncDesignDone;',ctx);
  const seen=()=>({start:!nodes.cwDesignStart.hidden,done:!nodes.cwDesignDone.hidden,cards:!options.hidden,intro:!intro.hidden,settings:!nodes.cwGenerationSettings.hidden});
  const at=(state,{job=null,quick=false,first=true,uploaded=false}={})=>{
    ctx.state=state;ctx.pendingJob=job;options.hidden=uploaded;
    classes.clear();if(first)classes.add('cw-designer-first');if(quick)classes.add('cw-quick-open');
    ctx.sync(uploaded);return seen();
  };
  const idle={start:true,done:false,cards:false,intro:false,settings:false},quick={start:false,done:false,cards:true,intro:true,settings:true};
  assert.deepEqual(at({head:null,designer_enabled:true}),idle,'nothing designed: the start card alone');
  assert.deepEqual(at({head:null},{quick:true}),quick,'the quick generator opened in step ١: its cards, as before');
  assert.deepEqual(at({head:null},{first:false}),quick,'an account without the designer: the cards, as before');
  assert.deepEqual(at({head:null},{job:{id:'j'}}),quick,'a job of its own: not called «not started» (the running note covers step ٢)');
  assert.deepEqual(at({head:null},{uploaded:true}),{...quick,cards:false},'an uploaded plan keeps its own step ٢');
  const J='6c8a60d3-71af-47c3-8bb5-fa0f2639d1e0';
  assert.deepEqual(at({head:'R1',history:[{revision_id:'R1',version:1,note:'توليد سريع',state:'DRAFT'}]}),quick,'a quick version already made: the cards');
  assert.deepEqual(at({head:'R1',history:[{revision_id:'R1',version:1,note:'تصميم ACS Designer · task:'+J,state:'DRAFT'}]}),
    {start:false,done:true,cards:false,intro:false,settings:true},'a finished design: «التصميم الكامل جاهز»');
  assert.match(source,/<div id="cwDesignStart" class="cw-card cw-notice" hidden><h2>لم يبدأ التصميم بعد<\/h2>/);
  assert.ok(source.includes('ثم اضغط «صمّم المشروع بالكامل». يصمّمه الذكاء الاصطناعي')&&source.includes("el('button','صمّم المشروع بالكامل',designer"),
    'the card names the designer\'s button by its own words');
  assert.ok(source.includes("$('cwDesignStartBrief').addEventListener('click',()=>{step(1,{record:true});$('cwBrief').focus();});"),'«ارجع إلى الوصف» goes to the description');
  assert.ok(source.includes("$('cwDesignStartQuick').addEventListener('click',()=>{quickOpen(true);step(1,{record:true});$('cwConfirmed').focus();});"),
    'the quick way opens step ١\'s numbers and confirmation first');
  console.log('PASS: step ٢ says a design has not started before offering the quick cards to a designer account');
}

// Audit UX3D-02: a villa whose top storey is a small roof annex (a stair head) kept its
// bedroom floor covered: «إخفاء السطح» cut the annex at plan height, over the floor slab
// that roofs the bedrooms. Without a separate roof, the storey under such an annex is cut.
{
  const level=(floor,w,d)=>({floor,box:{min:{x:0,z:0},max:{x:w,z:d}}});
  assert.equal(roofCutFloor([level(0,16,12),level(3.2,16,12),level(6.4,4,4)]),3.2,'a 4 × 4 m stair head over a 16 × 12 m floor: the floor under it');
  assert.equal(roofCutFloor([level(0,16,12),level(3.2,16,12),level(6.4,16,12)]),6.4,'a full top storey: itself');
  assert.equal(roofCutFloor([level(0,16,12),level(3.2,12,10)]),3.2,'a smaller upper floor still half the one below: itself');
  assert.equal(roofCutFloor([level(0,16,12)]),0,'one storey: itself');
  assert.ok(fs.readFileSync(new URL('../../public/app/ui/approved-viewer.mjs',import.meta.url),'utf8').includes('setCut(roofCutFloor(levels)+cutHeight);roofCut=true;'),'the roof button cuts there');
  console.log('PASS: «إخفاء السطح» shows the bedrooms under a small roof annex, not the annex\'s slab');
}
