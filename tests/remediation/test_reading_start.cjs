'use strict';
// «فهمنا من وصفك» before a full design, on the shipped page: a customer writes his description, presses
// «صمّم المشروع بالكامل», sees what ACS understood, corrects it, answers or not, and starts.
// The reading is answered by lib_reading_server.cjs, which refuses an unknown field as the server
// does; the rest is the real workspace behind its offline stand-ins (lib_member_browser.cjs).
// Every description is invented. No provider is asked.
// ACS_MEMBER_CASES: the names of the cases to run; ACS_MEMBER_OUTPUT: a folder for screenshots.
const assert=require('node:assert/strict');
const {cases,delay}=require('./lib_member_browser.cjs');
const {HOME,LONG,BOXED,MORE,GYM,gym,boxed,home,again,shops,Reader}=require('./lib_reading_server.cjs');

// The page of a signed-in customer whose server reads descriptions.
async function reads(K,size,options){
 const server=new Reader(options),context=await K.device({studio:false,...size,before:(a,s)=>server.before(a,s),change:(a,b)=>server.change(a,b)}),page=await context.newPage();
 await K.signIn(page);await K.idle(page);
 return {server,context,page};
}
const PHONE={width:393,height:851,phone:true},SMALL={width:360,height:740,phone:true},DESK={width:1280,height:900};
const dialog='#cwPaidConfirm',title=page=>page.locator('#cwPaidConfirmTitle').innerText();
const list=page=>page.waitForFunction(()=>document.querySelector('#cwPaidConfirm').open&&document.querySelector('#cwPaidConfirmTitle').textContent==='فهمنا من وصفك',null,{timeout:30000});
const says=(page,text)=>page.waitForFunction(t=>document.querySelector('.cw-reading [role=status]')?.textContent.includes(t),text,{timeout:20000});
const press=(page,key)=>page.locator(dialog+' [data-key="'+key+'"]').click();
const lines=page=>page.locator('.cw-reading-text').allInnerTexts();
// A number that says otherwise than his words opens the questions card above the button as he leaves the box: a
// press that starts before it is there ends on the card (today's page too). He sees it, then presses.
const floors=async(page,n)=>{await page.locator('#cwQuickToggle').click();await page.locator('#cwLevels').fill(n);await page.locator('#cwLevels').blur();await page.locator('#cwClarifications').waitFor({state:'visible'});};
// «ليس الآن»: the page goes on when the browser reports the dialog closed, a moment after it shuts.
const leave=async(K,page)=>{
 await page.locator('#cwCancelGenerate').click();
 await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm').open&&document.querySelector('#cwStatus')?.textContent.includes('لم يبدأ التصميم'),null,{timeout:10000});await K.idle(page);
};
const ask=async(page,words)=>{if(words)await page.locator('#cwBrief').fill(words);await page.locator('#cwDesignFull').click();};
const actions=(context,from=0)=>context.sent.slice(from).map(s=>s.action).filter(Boolean);
// Nothing of the dialog reaches past it, no button is smaller than a finger, no button's words are cut.
async function fits(page,least=44){
 const seen=await page.evaluate(least=>{
  const d=document.querySelector('#cwPaidConfirm'),box=d.getBoundingClientRect(),out=[];
  if(document.documentElement.scrollWidth>innerWidth)out.push('the page scrolls sideways');
  if(d.scrollWidth>d.clientWidth)out.push('the dialog scrolls sideways');
  if(box.left<0||box.right>innerWidth||box.top<0||box.bottom>innerHeight+1)out.push('the dialog leaves the screen');
  for(const n of d.querySelectorAll('button,input,p,li,h2,h3,small,span')){
   const r=n.getBoundingClientRect();if(!r.width||n.classList.contains('cw-sr'))continue;
   if(n.matches('li')&&getComputedStyle(n).listStyleType!=='none'&&parseFloat(getComputedStyle(n.parentElement).paddingInlineStart)<16)out.push('the bullet hangs outside: '+n.textContent.slice(0,40));
   if(r.left<box.left-1||r.right>box.right+1)out.push('outside: '+n.textContent.slice(0,40));
   if(n.matches('button,input')&&(r.height<least||r.width<least))out.push('small: '+(n.textContent||n.dataset.key)+' '+Math.round(r.width)+'x'+Math.round(r.height));
   if(n.matches('button,input')&&n.scrollWidth>n.clientWidth+1)out.push('cut: '+(n.textContent||n.value));
  }
  return out;
 },least);
 assert.deepEqual(seen,[]);
}

// The bar with the start stays at the bottom: what he opened or is on is never behind it.
const clear=(page,what)=>page.evaluate(what=>{
 const n=what?document.querySelector(what):document.activeElement,r=n.getBoundingClientRect(),bar=document.querySelector('#cwPaidConfirm .cw-actions').getBoundingClientRect(),top=document.querySelector('#cwPaidConfirm').getBoundingClientRect().top;
 return n.closest('.cw-actions')||r.top>=top-1&&r.bottom<=bar.top+1?'':'behind the bar: '+(what||n.dataset.key)+' '+Math.round(r.bottom)+' > '+Math.round(bar.top);
},what);

// ── the cases ───────────────────────────────────────────────────────────────
// The switch is closed: the server says nothing of it, and nothing is new.
const TODAY='أبغى فيلا من دورين على أرض 20 × 30 م، فيها مجلس رجال وصالة وأربع غرف نوم، بدون قبو، وفيها مصعد وصالة دائرية.';
async function closed(K){
 const context=await K.device({...PHONE,studio:false}),page=await context.newPage(),files=[];
 page.on('request',r=>{const path=new URL(r.url()).pathname;if(/\.m?js$/.test(path))files.push(path);});
 await K.signIn(page);await K.idle(page);
 const from=context.sent.length;
 await page.locator('#cwBrief').fill(TODAY);const text=await K.askDesign(page);
 assert.deepEqual(text.split('\n').map(s=>s.trim()).filter(Boolean),['بدء التصميم الكامل؟',
  'نوع المبنى: فيلا، كما في وصفك. يحوّل المصمم وصفك إلى مخططات ومجسم وملف AutoCAD، ويعرض الافتراضات ونتائج الفحص في التقرير. نرسل وصفك إلى خدمة ذكاء اصطناعي خارجية. عند إرفاق مخطط أو تعذّر بدء الطلب، نستخدم خدمة بديلة تحتفظ بجلسة التصميم. يستغرق عادةً من 20 إلى 37 دقيقة، وهو مجاني في الفترة التجريبية. النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص. يمكنك مغادرة الصفحة والعودة لمتابعته. سياسة الخصوصية',
  'سنقارن التصميم بما قرأناه في وصفك، ونعرض عليك كل فرق قبل الاعتماد:','عدد الأدوار: 2','أبعاد الأرض: 20 × 30 م','عدد غرف النوم: 4','مصعد: موجود','مجلس الرجال: موجود','قبو: لا يُرسم — كما في وصفك',
  'وبقية ما في وصفك يصل إلى المصمم كما كتبته، ثم يقارن الذكاء الاصطناعي التصميم بوصفك كله إن تيسّر، ويعرض لك النتيجة بندًا بندًا.',
  'في طلبك ما لا نرسمه بعد (1). سيبقى التصميم مسودة، ولا يُعتمد ما لم تثبت مطابقته لوصفك إلا بإقرارك. يمكنك تعديل الوصف قبل البدء.',
  '«صالة دائرية»: يُرسم بجدار خارجي منحني — الغرفة الدائرية بالكامل غير مدعومة بعد','ابدأ التصميم الكامل','تعديل الطلب','ليس الآن']);
 // the dialog's own parts, no more and no fewer, and the focus on the way back
 assert.deepEqual(await page.evaluate(()=>[[...document.querySelectorAll('#cwPaidConfirm [id]')].map(n=>n.id),document.querySelector('#cwPaidConfirm').className,document.activeElement.id]),
  [['cwPaidConfirmTitle','cwPaidConfirmDoubts','cwPaidConfirmText','cwPaidConfirmHeld','cwPaidConfirmHeldLead','cwPaidConfirmList','cwPaidConfirmMore','cwPaidConfirmNotDone','cwPaidConfirmNotDoneLead','cwPaidConfirmNotDoneList','cwConfirmGenerate','cwEditRequest','cwCancelGenerate'],'cw-dialog','cwCancelGenerate']);
 await K.shot(page,'switch-closed');
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const sent=context.sent.slice(from).filter(s=>s.action!=='generated_versions'&&s.action!=='job');
 const row={id:'stated-level_count',metric:'level_count',expected:2,source_id:'brief:text',evidence:'دورين',source_span:{start:13,end:18},source:'requested',confirmed:true};
 assert.deepEqual(sent,[
  {action:'design_rows',brief:TODAY,as_written:true,plot:{streets:[],setbacks_m:{},parking:{placement:'front_setback'},landing_entries:false}},
  {action:'design_rows',brief:TODAY,requirements:[row],as_written:true},
  {action:'design',job_id:sent[2].job_id,brief:TODAY,expected_head:null,confirmed:true,requirements:[row]}]);
 assert.equal(await page.locator('#cwDesignSends').isVisible(),false,'nothing is sent by the press alone, so nothing says it');
 assert.equal(await page.locator('#cwDesignFull').getAttribute('aria-describedby'),null,'nor is it read aloud');
 assert.ok(files.some(f=>f.endsWith('/ui/connected-workspace.mjs')),'the page\'s files were seen');
 assert.deepEqual(files.filter(f=>/brief-list/.test(f)),[],'the list\'s file is not fetched');
 assert.deepEqual(context.errors,[]);
}

// A phone: he waits, sees what was understood, corrects a number in two presses, answers, and starts.
async function phone(K){
 const {server,context,page}=await reads(K,PHONE,{trial:{designer_unlimited:false,designer_daily_limit:1,designer_limit_scope:'trial',designer_remaining:1,designer_pending:0}});server.held=true;
 // Before the press that sends his words: where they go, under the button itself.
 assert.match(await page.locator('#cwDesignSends').innerText(),/^عند الضغط نرسل وصفك إلى خدمة ذكاء اصطناعي خارجية لنقرأه، ثم نعرض عليك ما فهمناه قبل أن يبدأ التصميم\.$/);
 const said=()=>page.locator('#cwDesignFull').getAttribute('aria-describedby');
 assert.equal(await said(),'cwDesignSends');
 // A drawing he uploads is not read this way: the line goes, for the eye and for a screen reader.
 await page.locator('#cwStartMode').selectOption('upload');
 assert.equal(await page.locator('#cwDesignSends').isVisible(),false);assert.equal(await said(),null);
 await page.locator('#cwStartMode').selectOption('describe');
 assert.ok(await page.locator('#cwDesignSends').isVisible());assert.equal(await said(),'cwDesignSends');
 await page.locator('#cwBrief').fill(HOME);await page.locator('#cwDesignFull').scrollIntoViewIfNeeded();await K.shot(page,'393-0-before');
 assert.deepEqual(actions(context).filter(a=>a==='read_brief'),[],'typing sends nothing');
 await ask(page,HOME);await page.waitForFunction(()=>document.querySelector('#cwPaidConfirmTitle').textContent==='نقرأ وصفك الآن…');
 // While he waits: seconds, no promise, the way back in focus, and no start to press by mistake.
 await page.waitForFunction(()=>/مضى من الوقت: \d ثوانٍ/.test(document.querySelector('.cw-reading-clock').textContent),null,{timeout:15000});
 const waiting=await page.locator(dialog).innerText();
 assert.ok(!/دقيقة|دقائق|خلال|يستغرق/.test(waiting),'no guessed time: '+waiting);
 assert.match(waiting,/خدمة ذكاء اصطناعي خارجية/);assert.ok(await page.locator(dialog+' a:has-text("سياسة الخصوصية")').isVisible());
 assert.equal(await page.evaluate(()=>document.activeElement.id),'cwCancelGenerate');
 assert.equal(await page.locator('#cwCancelGenerate').innerText(),'أوقف الانتظار وارجع إلى وصفي');
 assert.equal(await page.locator('#cwConfirmGenerate').isVisible(),false);
 await fits(page);await K.shot(page,'393-1-waiting');
 server.held=false;await list(page);
 assert.deepEqual(await lines(page),['نوع المبنى: فيلا','أرض 20 × 30 م','دوران','مجلس رجال في الدور الأرضي','صالة في الدور الأرضي','مطبخان في الدور الأرضي','4 غرف نوم في الدور الأول','مصعد','بلا قبو','«ولا تنسون ركن القهوة»']);
 assert.equal(await title(page),'فهمنا من وصفك');assert.equal(await page.evaluate(()=>document.activeElement.id),'cwPaidConfirmTitle');
 const whole=await page.locator(dialog).innerText();assert.equal(whole.split('نوع المبنى').length-1,1,'the type is said once, by the list: '+whole);
 assert.match(whole,/\nيحوّل المصمم وصفك إلى مخططات/);
 assert.equal(await page.evaluate(()=>document.querySelector('#cwPaidConfirm').scrollTop),0);
 // The one free design is said where he reads first: the whole confirmation stands at the list's end, out of his sight.
 assert.match(await page.locator('.cw-reading > div > p').nth(1).innerText(),/^مجاني في الفترة التجريبية: تصميم كامل واحد لكل حساب\. يُحتسب التصميم حين يصلك\.$/);
 assert.equal(await clear(page,'.cw-reading > div > p:nth-child(2)'),'');
 assert.ok(await page.locator('#cwConfirmGenerate').isEnabled(),'a question does not lock the start');
 await fits(page);await K.shot(page,'393-2-list');
 // two presses: «غيّر», then +
 await press(page,'change 6');assert.equal(await clear(page,'.cw-reading-box'),'');await press(page,'more 6');
 await says(page,'صار في القائمة: 5 غرف نوم في الدور الأول.');
 assert.equal(await page.locator('.cw-reading-box input').inputValue(),'5');
 assert.ok((await page.locator('.cw-reading-lines li:has(.cw-reading-box)').innerText()).includes('صحّحته إلى 5'));
 await fits(page);await K.shot(page,'393-3-change-number');
 // a number the line can not hold is said and not taken
 await page.locator('.cw-reading-box input').fill('99');await press(page,'change 6');
 assert.equal(await page.locator('.cw-reading-wrong').innerText(),'اكتب عددًا من 1 إلى 40.');await fits(page);await K.shot(page,'393-4-wrong-number');
 await page.locator('.cw-reading-box input').fill('٦');await press(page,'change 6');await says(page,'6 غرف نوم');
 assert.equal(await page.locator('.cw-reading-box').count(),0);
 // the last row in sight: its box opens where he can see it
 await page.locator(dialog).evaluate(d=>{const li=d.querySelector('[data-key="change 9"]').closest('li'),bar=d.querySelector('.cw-actions');d.scrollTop+=li.getBoundingClientRect().bottom-bar.getBoundingClientRect().top;});
 await press(page,'change 9');assert.equal(await clear(page,'.cw-reading-box'),'');await press(page,'change 9');
 await press(page,'change 8');await press(page,'state 8');await says(page,'بلا مصعد');
 await press(page,'change 4');await press(page,'drop 4');await says(page,'أزلناه من القائمة: صالة في الدور الأرضي.');
 assert.equal(await page.evaluate(()=>document.activeElement.dataset.key),'undo 4','the way to take it back is where he pressed');
 await fits(page);await K.shot(page,'393-5-changed');
 await press(page,'answer 7 room');await says(page,'سجّلنا جوابك: لكل غرفة.');
 assert.equal(await page.locator('[data-key="answer 7 room"]').getAttribute('aria-pressed'),'true');
 await K.shot(page,'393-6-answered');
 const from=context.sent.length;await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const design=context.sent.slice(from).find(x=>x.action==='design'),read=context.sent.find(x=>x.action==='read_brief');
 assert.deepEqual(design,{action:'design',job_id:design.job_id,brief:HOME,expected_head:null,confirmed:true,
  reading:{job_id:read.job_id,answers:{7:'room'},changes:{4:{drop:true},6:{value:6},8:{state:'ruled_out'}}}});
 assert.equal(actions(context).filter(a=>a==='read_brief').length,1);assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);assert.deepEqual(context.outside,[]);
}
// The smallest phone and a long description: grouped, folded with its count, and the questions first.
async function longList(K){
 const {server,context,page}=await reads(K,SMALL);
 await ask(page,LONG);await list(page);
 const seen=await lines(page);assert.ok(seen.length<=20,String(seen.length));
 for(const must of ['أرض 40 × 50 م','3 أدوار','بلا مسبح','بلا قبو'])assert.ok(seen.includes(must),must);
 const fold=page.locator('[data-key="fold"]'),count=Number((await fold.innerText()).match(/\d+/)[0]);
 assert.match(await page.locator('.cw-reading').innerText(),/^سؤالان قبل أن تبدأ$/m);
 await fits(page);await K.shot(page,'360-1-long');
 await page.locator('#cwPaidConfirm').evaluate(d=>{d.scrollTop=d.scrollHeight;});await K.shot(page,'360-2-long-end');
 assert.equal(await fold.getAttribute('aria-expanded'),'false');
 await fold.click();const all=await lines(page);
 assert.equal(all.length,seen.length+count,'the button says how many it holds');assert.equal(await fold.innerText(),'اعرض أقل');
 assert.equal(await page.evaluate(()=>document.activeElement.dataset.key),'fold');
 await fits(page);
 await page.locator('[data-key="change 20"]').click();await fits(page);await K.shot(page,'360-3-change-far');
 await press(page,'drop 20');await says(page,'أزلناه');await fold.click();
 assert.ok((await lines(page)).includes('غرفة رقم 17 بنافذة على الحوش'),'a line he touched is not folded away');
 // A question his own words answer: back to them, and nothing he did is lost.
 await press(page,'leave 36');await says(page,'تركت السؤال. يقرؤه المصمم في وصفك ويقرره.');await press(page,'complete 3');
 // the browser reports «closed» a moment after the dialog shuts, and the page takes him to his words on that report
 await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm').open&&document.activeElement.id==='cwBrief',null,{timeout:10000});
 assert.equal(await page.locator('#cwBrief').inputValue(),LONG);await K.says(page,'لم يبدأ التصميم',10000);
 assert.match(await K.status(page),/^لم يبدأ التصميم\. وصفك وما غيّرته في القائمة محفوظان في هذه الصفحة\.$/);
 await ask(page);await list(page);
 assert.equal(await page.locator('.cw-reading-dropped').count(),1);assert.equal(await page.locator('[data-key="leave 36"]').getAttribute('aria-pressed'),'true');
 assert.equal(actions(context).filter(a=>a==='read_brief').length,1,'read once');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// A desk and a keyboard alone: from the button to the start.
async function keyboard(K){
 const {server,context,page}=await reads(K,DESK);
 const at=()=>page.evaluate(()=>document.activeElement.dataset?.key||document.activeElement.id);
 const to=async key=>{for(let i=0;i<60;i++){if(await at()===key){assert.equal(await clear(page),'');return;}await page.keyboard.press('Tab');}throw new Error('Tab does not reach '+key);};
 const ringed=()=>page.evaluate(()=>{const s=getComputedStyle(document.activeElement);return s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0||s.boxShadow!=='none';});
 await page.locator('#cwBrief').fill(HOME);await page.locator('#cwDesignFull').focus();await page.keyboard.press('Enter');await list(page);
 await fits(page);await K.shot(page,'1280-1-list');
 await to('answer 7 building');assert.ok(await ringed());await page.keyboard.press('Space');await says(page,'للمبنى كله');assert.equal(await at(),'answer 7 building','focus stays');
 await to('change 5');await page.keyboard.press('Enter');assert.equal(await at(),'less 5');
 await page.keyboard.press('Tab');assert.equal(await at(),'number 5');
 assert.equal(await page.evaluate(()=>document.activeElement.getAttribute('aria-label')),'مطبخان في الدور الأرضي');
 await page.keyboard.press('Control+A');await page.keyboard.type('3');await says(page,'3 مطابخ في الدور الأرضي');
 assert.equal(await at(),'number 5','the list was told and he goes on typing');await K.shot(page,'1280-2-typing');
 // Esc puts it back and closes the box, not the dialog; Enter keeps it.
 await page.keyboard.press('Escape');assert.equal(await at(),'change 5');assert.ok(await page.locator(dialog).isVisible());
 await says(page,'مطبخان في الدور الأرضي');assert.equal(await page.locator('.cw-reading-mark:visible').count(),0);
 await page.keyboard.press('Enter');await page.keyboard.press('Tab');await page.keyboard.press('Control+A');await page.keyboard.type('4');await page.keyboard.press('Enter');
 assert.equal(await at(),'change 5');await says(page,'4 مطابخ في الدور الأرضي');
 // A change that raises a question says so on its line, and the way to it is one press.
 await page.keyboard.press('Shift+Tab');await to('change 1');await page.keyboard.press('Enter');await page.keyboard.press('Enter');await says(page,'تغييرك هذا يحتاج جوابًا منك.');
 await to('to 6');await K.shot(page,'1280-3-raised');await page.keyboard.press('Enter');assert.equal(await at(),'answer 6 n6');
 await page.keyboard.press('Tab');await page.keyboard.press('Enter');await says(page,'سجّلنا جوابك: دور واحد. وأزلنا من القائمة: غرف النوم في الدور الأول.');
 await fits(page);await K.shot(page,'1280-4-answered');
 const from=context.sent.length;await to('cwConfirmGenerate');await page.keyboard.press('Enter');await K.running(page);
 assert.deepEqual(context.sent.slice(from).find(x=>x.action==='design').reading,{job_id:context.sent.find(x=>x.action==='read_brief').job_id,answers:{6:'n1',7:'building'},changes:{1:{value:1},5:{value:4}}});
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// The reading fails: why, his words untouched, another try, and the start as he wrote it, which is today's.
async function failed(K){
 const {server,context,page}=await reads(K,PHONE);
 server.fails=['ACS_TIMEOUT','تعذّرت قراءة وصفك آليًا الآن: لم يصل الرد في وقته. ابدأ بوصفك كما كتبته، أو أعد المحاولة.'];
 await ask(page,HOME);const off=()=>page.waitForFunction(()=>document.querySelector('#cwPaidConfirmTitle').textContent==='تعذّرت قراءة وصفك آليًا الآن',null,{timeout:20000});
 await off();
 assert.match(await page.locator('.cw-reading').innerText(),/لم يصل الرد في وقته\. يصل وصفك كله إلى المصمم كما كتبته\. ابدأ به الآن، أو أعد المحاولة\./);
 assert.deepEqual(await page.locator(dialog+' .cw-actions button:visible').allInnerTexts().then(all=>all.slice(0,2)),['ابدأ بوصفي كما كتبته','أعد المحاولة']);
 assert.ok(await page.locator('#cwPaidConfirmHeld').isVisible(),'what the page read by itself stands, as today');
 await fits(page);await K.shot(page,'393-7-failed');
 server.fails=null;await press(page,'retry');await list(page);assert.equal(await page.locator('[data-key="retry"]').count(),0);
 // and once more, to start without it: nothing of the reading goes along, and what he corrected is named before he starts
 await press(page,'change 6');await press(page,'more 6');await says(page,'5 غرف نوم');
 await leave(K,page);server.fails=['PROVIDER_FAILED','تعذّرت قراءة وصفك آليًا الآن: تعذّر الوصول إلى الخدمة. ابدأ بوصفك كما كتبته، أو أعد المحاولة.'];
 await ask(page,TODAY);await off();
 assert.match(await page.locator('.cw-reading').innerText(),/تغييرات لا تُرسل إن بدأت الآن\s+«4 غرف نوم في الدور الأول»: صحّحته إلى 5\s+أعد المحاولة، أو اكتبها في وصفك\./);
 await fits(page);await page.locator('.cw-reading-ask').scrollIntoViewIfNeeded();await K.shot(page,'393-16-unsent');const from=context.sent.length;
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const design=context.sent.slice(from).find(x=>x.action==='design');
 assert.deepEqual(Object.keys(design).sort(),['action','brief','confirmed','expected_head','job_id','requirements']);assert.equal(design.brief,TODAY);
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// He never waits against his will and never pays twice: stop, come back, change the words, load the page again.
async function comingBack(K){
 const {server,context,page}=await reads(K,PHONE),readings=()=>context.sent.filter(x=>x.action==='read_brief');
 server.held=true;await ask(page,HOME);await page.waitForFunction(()=>/ث(ان|وان)/.test(document.querySelector('.cw-reading-clock')?.textContent||''),null,{timeout:15000});
 await page.locator('#cwCancelGenerate').click();await K.says(page,'أوقفت الانتظار ولم يبدأ التصميم.');
 assert.equal(await page.locator('#cwBrief').inputValue(),HOME);await delay(3000);
 const asked=context.sent.length;await ask(page);
 await page.waitForFunction(()=>/[3-9] ثوانٍ|1\d ثانية/.test(document.querySelector('.cw-reading-clock')?.textContent||''),null,{timeout:2500});   // the clock went on
 assert.equal(readings().length,1);
 // other words while it runs: the old reading ends first, then these are read
 await leave(K,page);await ask(page,LONG);
 await page.waitForFunction(()=>document.querySelector('.cw-reading-more')?.textContent.includes('تعمل الآن قراءة بدأتها قبل هذه'),null,{timeout:8000});
 await K.shot(page,'393-8-other-first');
 server.held=false;await list(page);assert.deepEqual(readings().map(x=>x.brief),[HOME,LONG]);assert.ok((await lines(page)).includes('3 أدوار'));
 await leave(K,page);
 // The page is loaded again while a reading runs: it is not taken for a design, and is followed when he presses.
 server.held=true;const third=HOME+' والواجهة بيضاء.';server.books[third]=server.books[HOME];
 await ask(page,third);await page.locator('.cw-reading-clock').waitFor();await leave(K,page);
 await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);
 assert.equal(await page.locator('#cwPaidConfirm').isVisible(),false);assert.ok(await page.locator('#cwDesignFull').isEnabled());
 await ask(page,third);await page.locator('.cw-reading-clock').waitFor();server.held=false;await list(page);
 assert.equal(server.reads,3,'three descriptions, three readings');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// No connection: said, tried again by itself, given up with a way on; a change made meanwhile is kept.
async function offline(K){
 const {server,context,page}=await reads(K,PHONE);
 server.held=true;await ask(page,HOME);await page.locator('.cw-reading-clock').waitFor();server.down=true;
 await page.waitForFunction(()=>document.querySelector('.cw-reading-more')?.textContent.startsWith('انقطع الاتصال. نعيد المحاولة تلقائيًا'),null,{timeout:15000});
 await fits(page);await K.shot(page,'393-9-offline');
 server.down=server.held=false;await list(page);
 server.down=true;await press(page,'change 6');await press(page,'less 6');
 await page.waitForFunction(()=>document.querySelector('.cw-reading-more')?.textContent.startsWith('لم تتحدّث القائمة بعد'),null,{timeout:8000});
 assert.ok((await page.locator('.cw-reading-lines li:has(.cw-reading-box)').innerText()).includes('صحّحته إلى 3'));
 server.down=false;await says(page,'3 غرف نوم في الدور الأول');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors.filter(e=>!/fetch/i.test(e)),[]);
}
// A number the line can not hold starts nothing: he stays on it and is told why. What he typed on the way to it is not his.
async function refusedNumber(K){
 const {server,context,page}=await reads(K,SMALL),box=page.locator('.cw-reading-box input'),sent=()=>actions(context).filter(a=>a==='design').length;
 const stays=async value=>{
  await page.locator('#cwConfirmGenerate').click();await delay(600);
  assert.deepEqual([await page.locator(dialog).evaluate(d=>d.open),sent(),await box.inputValue(),await page.evaluate(()=>document.activeElement.dataset.key),await page.locator('.cw-reading-wrong').innerText()],[true,0,value,'number 6','اكتب عددًا من 1 إلى 40.']);
  assert.equal(await clear(page,'.cw-reading-wrong'),'');
 };
 await ask(page,HOME);await list(page);await press(page,'change 6');
 await box.fill('70000');await stays('70000');await fits(page);await K.shot(page,'360-4-refused-number');
 await box.fill('');await stays('');
 // 4, 40, 400: the 40 he passed is not what he asked for
 await box.press('Control+A');await box.pressSequentially('400',{delay:500});await stays('400');
 assert.ok((await lines(page)).includes('4 غرف نوم في الدور الأول'));assert.equal(await page.locator('.cw-reading-mark:visible').count(),0);
 await leave(K,page);await ask(page);await list(page);assert.ok((await lines(page)).includes('4 غرف نوم في الدور الأول'));
 // a number taken before is what stands again, and a box put back with Esc holds nothing up
 await press(page,'change 6');await press(page,'more 6');await says(page,'5 غرف نوم');await box.press('Control+A');await box.pressSequentially('400',{delay:400});await stays('400');
 await says(page,'5 غرف نوم');await box.fill('7');await box.blur();await says(page,'7 غرف نوم');await box.press('Control+A');await box.pressSequentially('400',{delay:400});await stays('400');await says(page,'7 غرف نوم');
 await page.keyboard.press('Escape');assert.equal(await box.count(),0);await says(page,'4 غرف نوم');
 await press(page,'change 6');await box.fill('٦');const from=context.sent.length;
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 assert.deepEqual(context.sent.slice(from).find(x=>x.action==='design').reading.changes,{6:{value:6}},'a number it can hold goes with the start at once');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// «محلات», and no word of how many: no number of ours stands in the box. He may give one, or leave it so.
async function noNumber(K){
 const {server,context,page}=await reads(K,PHONE,{books:{[HOME]:shops}}),box=page.locator('.cw-reading-box input'),line='محلات في الدور الأرضي';
 await ask(page,HOME);await list(page);assert.ok((await lines(page)).includes(line));
 await press(page,'change 10');assert.equal(await box.inputValue(),'');await fits(page);await K.shot(page,'393-15-no-number');
 await press(page,'change 10');assert.equal(await box.count(),0,'nothing typed, nothing to refuse');
 await press(page,'change 10');await press(page,'more 10');await says(page,'محل في الدور الأرضي');assert.equal(await box.inputValue(),'1');
 await box.fill('3');await says(page,'3 محلات في الدور الأرضي');await press(page,'back 10');await says(page,line);assert.equal(await page.locator('.cw-reading-mark:visible').count(),0);
 await press(page,'change 10');await box.focus();await box.fill('5');await box.fill('');
 const from=context.sent.length;await page.locator('#cwConfirmGenerate').click();await K.running(page);
 assert.deepEqual(context.sent.slice(from).find(x=>x.action==='design').reading.changes,{},'what he typed and took away again is no number of his');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// What the list itself can not correct (the land, the type of building) has a way to be corrected, and the way back
// to his words is always there.
async function wrongLine(K){
 const {server,context,page}=await reads(K,SMALL),button=key=>page.locator(dialog+' [data-key="'+key+'"]'),opens=()=>page.locator('.cw-reading-box button:visible').allInnerTexts();
 const back=async()=>{await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm').open&&document.activeElement.id==='cwBrief');await K.says(page,'لم يبدأ التصميم. وصفك وما غيّرته');};
 await ask(page,HOME);await list(page);
 assert.deepEqual(await page.locator('#cwPaidConfirm .cw-actions button:visible').allInnerTexts(),['ابدأ التصميم الكامل','أعدّل وصفي','ليس الآن']);
 assert.equal(await button('change 2').innerText(),'ليس صحيحًا');assert.equal(await button('change 2').getAttribute('aria-label'),'ليس صحيحًا: أرض 20 × 30 م');
 assert.equal(await button('change 4').innerText(),'غيّر','what can be changed here says so');
 await press(page,'change 2');assert.deepEqual(await opens(),['اكتب الصحيح في وصفك','لم أقصد هذا']);assert.equal(await button('change 2').innerText(),'أغلق');
 await fits(page);await K.shot(page,'360-5-wrong-line');
 await press(page,'drop 2');await says(page,'أزلناه من القائمة: أرض 20 × 30 م.');await press(page,'undo 2');
 await press(page,'change 2');await press(page,'write 2');await back();
 await ask(page);await list(page);const type='change نوع المبنى:0';
 assert.equal(await button(type).getAttribute('aria-label'),'ليس صحيحًا: فيلا');await press(page,type);assert.deepEqual(await opens(),['اختر النوع الصحيح فوق وصفك']);
 await fits(page);await K.shot(page,'360-6-wrong-type');
 await press(page,'write نوع المبنى:0');await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm').open&&document.activeElement.closest('#cwTypeChips'));
 await K.says(page,'لم يبدأ التصميم. اختر نوع المبنى');assert.ok(await page.locator('#cwTypeChips [data-type]').first().isVisible());
 await ask(page);await list(page);await page.locator('#cwEditRequest').click();await back();
 assert.equal(actions(context).filter(a=>a==='design').length,0);assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// He corrects the list, completes his description, loads the page again: what he corrected is in the new list, or named.
async function carried(K){
 const other=line=>Object.assign(line(5),{quote:'ومطبخ',count:[1,1,6]});      // what he wrote of the kitchens reads otherwise now
 const {server,context,page}=await reads(K,PHONE,{books:{[HOME]:home,[MORE]:()=>again(3,other)}}),mine=()=>page.evaluate(()=>Object.keys(localStorage).filter(k=>k.startsWith('acs_brief_reading:')));
 await ask(page,HOME);await list(page);
 await press(page,'change 6');await press(page,'more 6');await says(page,'5 غرف نوم');await press(page,'change 6');
 await press(page,'change 5');await press(page,'more 5');await says(page,'3 مطابخ');await press(page,'change 5');
 await press(page,'change 8');await press(page,'state 8');await says(page,'بلا مصعد');await press(page,'answer 7 room');await says(page,'سجّلنا جوابك');
 await page.locator('#cwEditRequest').click();await K.says(page,'لم يبدأ التصميم. وصفك وما غيّرته في القائمة محفوظان في هذه الصفحة.');await K.idle(page);
 const same=async()=>{
  const shown=await lines(page);for(const must of ['5 غرف نوم في الدور الأول','بلا مصعد','حمام لكل غرفة'])assert.ok(shown.includes(must),must+' in '+shown);
  const box=await page.locator('.cw-reading-ask:has([data-key="seen"])').innerText();
  assert.equal(box.split('\n').map(t=>t.trim()).filter(Boolean).join('|'),'تغييرات لم نستطع إبقاءها|«مطبخان في الدور الأرضي»: صحّحته إلى 3|أعدها في القائمة، أو اكتبها في وصفك.|تم');
 };
 await ask(page,MORE);await list(page);await says(page,'تغييرات لم نستطع إبقاءها: «مطبخان في الدور الأرضي»: صحّحته إلى 3.');await page.locator('.cw-reading-text:text-is("بلا مصعد")').waitFor();
 await same();await fits(page);await K.shot(page,'393-14-carried');
 await page.reload();await K.says(page,'مشروعك جاهز');await K.idle(page);
 await ask(page,MORE);await list(page);await page.locator('.cw-reading-text:text-is("بلا مصعد")').waitFor();await same();assert.equal(server.reads,2,'nothing is read again');
 await press(page,'seen');assert.equal(await page.locator('[data-key="seen"]').count(),0);assert.equal(await page.evaluate(()=>document.activeElement.id),'cwPaidConfirmTitle');
 const from=context.sent.length;await page.locator('#cwConfirmGenerate').click();await K.running(page);
 assert.deepEqual(context.sent.slice(from).find(x=>x.action==='design').reading,{job_id:context.sent.filter(x=>x.action==='read_brief')[1].job_id,answers:{10:'room'},changes:{9:{value:5},11:{state:'ruled_out'}}});
 // signed out, nothing of his list is left on the device
 assert.equal((await mine()).length,1);
 await page.evaluate(()=>{window.__his=true;document.querySelector('#cwLogout').click();});
 await page.waitForFunction(()=>!window.__his&&document.querySelector('#acsAuthEmailToggle')?.getClientRects().length>0,null,{timeout:60000});
 assert.deepEqual(await mine(),[]);
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// The reading is out of date when he starts: said, read again, shown again, and then it starts.
async function outOfDate(K){
 const {server,context,page}=await reads(K,PHONE);
 await ask(page,HOME);await list(page);await press(page,'change 6');await press(page,'more 6');await says(page,'5 غرف نوم');
 server.stale=1;server.jobs.clear();const from=context.sent.length;
 await page.locator('#cwConfirmGenerate').click();await list(page);
 await page.waitForFunction(()=>document.querySelector('.cw-reading-more')?.textContent==='قرأنا وصفك من جديد، وبقي ما غيّرته في القائمة كما هو.');
 assert.equal(await K.status(page),'تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.','no failure is left on the page behind it');
 await fits(page);await K.shot(page,'393-10-read-again');
 assert.deepEqual(actions(context,from).filter(a=>['design','read_brief'].includes(a)),['design','read_brief']);assert.equal(server.designs.length,0);
 await page.locator('#cwConfirmGenerate').click();await K.running(page);assert.equal(server.designs.length,1);assert.deepEqual(server.designs[0].reading.changes,{6:{value:5}},'his correction goes with the start');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// A box that says otherwise than his words is shown with the list, and goes with the start.
async function boxes(K){
 const {server,context,page}=await reads(K,PHONE);
 await page.locator('#cwBrief').fill(HOME);await floors(page,'3');
 await ask(page);await list(page);
 assert.match(await page.locator('.cw-reading').innerText(),/^خانات تخالف وصفك$[^]*إن بدأت الآن نأخذ بما كتبته في الخانات: عدد الأدوار 3\.$/m);
 await fits(page);await K.shot(page,'393-11-boxes');
 const from=context.sent.length;
 await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const design=context.sent.slice(from).find(x=>x.action==='design'),read=context.sent.find(x=>x.action==='read_brief');
 assert.equal(design.brief,HOME+'\nعدد الأدوار: 3');
 // his box is his row, whatever was read in his words, and what he was shown is told to the designer
 assert.deepEqual(design.requirements.map(r=>[r.metric,r.expected,r.source_id]),[['level_count',3,'brief:form']]);
 assert.deepEqual(design.as_written,['تعارض بين الوصف والحقول في عدد الأدوار: الوصف يذكر «دورين» والحقل 3. صحّح أحدهما قبل التصميم.']);
 assert.equal(read.brief,design.brief,'the words read are the words sent');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// The same box, when the reading asks about it: said once, and what happens if he leaves it is said there.
async function boxAsked(K){
 const {server,context,page}=await reads(K,PHONE,{books:{[HOME]:null,[BOXED]:boxed}});
 // the type he chose goes with the reading, with his answers and with the start
 await page.locator('#cwTypeChips [data-type="villa"]').click();await page.locator('#cwBrief').fill(HOME);await floors(page,'3');
 await ask(page);await list(page);
 const said=await page.locator('.cw-reading').innerText();
 assert.ok(!said.includes('خانات تخالف وصفك'),said);assert.equal(said.split('عدد الأدوار: 3').length-1,2,'the question and its choice, and no line of its own');
 assert.match(said,/إن تركته نأخذ بما كتبته في الخانات: عدد الأدوار 3\./);
 await fits(page);await K.shot(page,'393-13-box-asked');
 await press(page,'answer 1 n1');await says(page,'سجّلنا جوابك: دورين.');assert.ok(!(await page.locator('.cw-reading').innerText()).includes('إن تركته'));
 assert.ok((await lines(page)).includes('دوران'));
 const from=context.sent.length;await page.locator('#cwConfirmGenerate').click();await K.running(page);
 const design=context.sent.slice(from).find(x=>x.action==='design');
 assert.deepEqual([design.brief,design.reading.answers,design.as_written],[BOXED,{1:'n1'},undefined]);
 for(const action of ['read_brief','answer_reading','design'])assert.equal(context.sent.filter(x=>x.action===action).at(-1).building_type,'villa',action);
 assert.equal(await page.locator('#cwBrief').inputValue(),HOME,'his own words stay in the box, without what ACS wrote after them');
 assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
}
// The page at twice its size (half the width of the screen), and a phone with letters twice as large: nothing is cut,
// nothing scrolls sideways, and the buttons at the foot leave the list its room.
const twice=page=>page.evaluate(()=>{
 const all=[...document.querySelectorAll('#cwPaidConfirm, #cwPaidConfirm *')];
 for(const n of all)n.style.fontSize='';
 const sizes=all.map(n=>parseFloat(getComputedStyle(n).fontSize));all.forEach((n,i)=>{n.style.fontSize=2*sizes[i]+'px';});
});
const room=page=>page.evaluate(()=>{
 const d=document.querySelector('#cwPaidConfirm'),foot=d.querySelector('.cw-actions').getBoundingClientRect(),box=d.getBoundingClientRect();
 return Math.round(100*Math.max(0,Math.min(box.bottom,foot.bottom)-Math.max(box.top,foot.top))/box.height);
});
async function large(K){
 for(const [name,size,letters] of [['196',{width:196,height:425,phone:true},false],['letters',PHONE,true],['1280-letters',DESK,true]]){
  const {server,context,page}=await reads(K,size),see=async key=>{if(letters){await twice(page);await delay(150);}await fits(page);if(key)assert.equal(await clear(page,key),'');};
  await ask(page,HOME);await list(page);await see();await K.shot(page,name+'-1-list');
  assert.ok(await room(page)<=33,name+': the foot takes '+await room(page)+' % of the dialog');
  await press(page,'change 6');await see();await page.locator('.cw-reading-box input').focus();await K.shot(page,name+'-2-number');
  await page.locator('.cw-reading-box input').fill('70000');await page.locator('#cwConfirmGenerate').click();await see('.cw-reading-wrong');await K.shot(page,name+'-3-refused');
  await page.keyboard.press('Escape');await press(page,'change 2');await see();await page.locator('.cw-reading-box button').first().focus();await K.shot(page,name+'-4-wrong-line');
  await press(page,'change 2');await see();
  for(const id of ['cwConfirmGenerate','cwEditRequest','cwCancelGenerate']){await page.locator('#'+id).scrollIntoViewIfNeeded();assert.ok(await page.locator('#'+id).isVisible(),id);}
  await K.shot(page,name+'-5-foot');await page.locator('#cwCancelGenerate').click();await K.says(page,'لم يبدأ التصميم.');
  assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);
 }
}
// A building the page's word rule is not sure of («سكني أم منتجع؟»): his words are read first, and the list asks
// about it once. Only a start without the reading is asked by the rule, as today.
async function building(K){
 const {server,context,page}=await reads(K,PHONE,{books:{[GYM]:gym}}),rule=()=>page.locator('#cwTypeAsk').isVisible();
 await ask(page,GYM);await list(page);assert.equal(await rule(),false);
 const box=await page.locator(dialog).innerText();
 assert.match(box,/لم نعرف نوع المبنى من وصفك\. ما أقرب نوع له؟\s+سكني\s+مبنى مكاتب\s+مبنى تجاري\s+نوع آخر، أختاره فوق وصفي\s+اتركه للمصمم/);
 assert.doesNotMatch(box,/نوع المبنى:/,'no second word for what is asked');
 assert.match(box,/مسطح البناء 300 م² تقريبًا/);assert.doesNotMatch(box,/لم نقرأ/,'the list read it: the rule that did not is silent');
 await fits(page);await K.shot(page,'393-13-type');
 // Another type: back to the types above his words, and nothing started.
 await press(page,'other 0');
 await page.waitForFunction(()=>!document.querySelector('#cwPaidConfirm').open&&document.activeElement.dataset.type&&document.querySelector('#cwStatus').textContent.startsWith('لم يبدأ التصميم. اختر نوع المبنى'),null,{timeout:10000});
 await page.waitForFunction(()=>{const top=document.querySelector('#designWorkspace').scrollTop,was=window.acsTop;window.acsTop=top;return top===was;},null,{timeout:10000,polling:200});     // the message moved it
 const seen=await page.evaluate(()=>{const box=document.querySelector('#cwTypeChips').getBoundingClientRect(),first=document.activeElement.getBoundingClientRect();
  return {top:box.top,first:first.top,over:document.elementFromPoint(first.left+first.width/2,first.top+first.height/2)===document.activeElement,hidden:document.querySelectorAll('#cwTypeChips [data-type][hidden]').length};});
 assert.ok(seen.top>=0&&seen.over&&seen.first<400,'the types stand in front of him: '+JSON.stringify(seen));assert.equal(seen.hidden,0,'every type, not the first few');await K.shot(page,'393-14-types');
 await ask(page);await list(page);await press(page,'answer 0 commercial');await says(page,'سجّلنا جوابك: مبنى تجاري.');
 assert.match(await page.locator('.cw-reading-lines').first().innerText(),/^نوع المبنى: مبنى تجاري/);await fits(page);
 // The reading fails for his words as he changed them: what the rule could not read is said, and it asks before the start.
 await leave(K,page);server.fails=['ACS_TIMEOUT','تعذّرت قراءة وصفك آليًا الآن: لم يصل الرد في وقته. ابدأ بوصفك كما كتبته، أو أعد المحاولة.'];
 await ask(page,GYM.replace('عصير.','عصير وقهوة.'));
 await page.waitForFunction(()=>document.querySelector('#cwPaidConfirmTitle').textContent==='تعذّرت قراءة وصفك آليًا الآن',null,{timeout:20000});
 assert.match(await page.locator('#cwPaidConfirmNotDone').innerText(),/لم نقرأ/);
 await page.locator('#cwConfirmGenerate').click();await page.locator('#cwTypeAsk').waitFor({state:'visible',timeout:10000});
 assert.match(await page.locator('#cwTypeAskText').innerText(),/^هل تقصد «سكني»/);assert.deepEqual(server.designs,[],'nothing is sent before he answers');
 // He pressed the start: that nothing began, and the way on, are said.
 await K.says(page,'لم يبدأ التصميم بعد. اختر نوع المبنى، ثم اضغط «صمّم المشروع بالكامل».',10000);
 // Answered there, the choice is his: the next start goes.
 await page.locator('#cwTypeAsk [data-answer="residential"]').click();assert.deepEqual(server.refusals,[]);assert.deepEqual(context.errors,[]);assert.deepEqual(context.outside,[]);
}
// The list in the dark colours of a phone at night.
async function dark(K){
 const {context,page}=await reads(K,{...PHONE,scheme:'dark'});
 await ask(page,HOME);await list(page);assert.doesNotMatch(await page.locator(dialog).innerText(),/كما في وصفك/,'the type stands in the list, and is not said twice');
 await press(page,'change 6');await press(page,'answer 7 room');await fits(page);await K.shot(page,'393-12-dark');assert.deepEqual(context.errors,[]);
}

cases('test_reading_start',Number(process.env.ACS_MEMBER_PORT||9120),[
 ['closed','the switch closed: the same requests, the same dialog, and the list\'s file is not fetched',closed],
 ['phone','a phone: the wait, the list, a number in two presses, an answer, and the start that carries them',phone],
 ['long','the smallest phone and a long description: folded with its count, and back to his words',longList],
 ['keyboard','a desk with a keyboard alone, from the button to the start',keyboard],
 ['failed','a reading that fails: another try, or the start as he wrote it',failed],
 ['back','stopped, pressed again, words changed, the page loaded again: nothing is read twice',comingBack],
 ['offline','no connection: said, tried again, and what he changed is kept',offline],
 ['wrong-line','a line the list can not correct has a way to his words, and so has the whole list',wrongLine],
 ['no-number','things he asked for with no number: none of ours stands there, and he may give his',noNumber],
 ['refused-number','a number the line can not hold starts nothing and is said',refusedNumber],
 ['carried','he completes his description and loads the page again: his corrections stay, or are named',carried],
 ['stale','a reading out of date is read again and shown again before anything starts',outOfDate],
 ['boxes','a box that says otherwise than his words is shown with the list',boxes],
 ['box-asked','the same box as a question: said once, with what becomes of it if he leaves it',boxAsked],
 ['large','at twice the size, and with letters twice as large, nothing is cut and the foot leaves the list its room',large],
 ['building','a building the word rule is not sure of: read first, asked once on the list',building],
 ['dark','the list in dark colours',dark],
]);
