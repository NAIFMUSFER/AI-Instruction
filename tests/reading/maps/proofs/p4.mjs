const A='/home/user/wt/r1/public/app/';
const P=await import(A+'core/brief-program.mjs'),T=await import(A+'core/typed-lines.mjs'),B=await import(A+'core/building-type.mjs'),L=await import(A+'core/plot-rules.mjs'),D=await import(A+'core/brief-decisions.mjs'),R=await import(A+'core/residential-program.mjs'),S=await import(A+'ui/design-start.mjs');
const show=(t,f)=>{try{const v=f();console.log('\n# '+t+'\n'+JSON.stringify(v));}catch(e){console.log('\n# '+t+'\nTHROWS '+(e.code||'')+' '+e.message);}};
const quick=(brief,o={})=>{const r=P.buildBriefProgram({brief,type:'residential',width:'20',depth:'25',levels:'2',buildingWidth:'',buildingDepth:'',units:'',unitsScope:'total',rows:[],savedRequirements:[],siteOptional:false,...o});return r.requirements.map(x=>x.metric+(x.role?':'+x.role:'')+'='+x.expected+' '+x.source+' '+x.source_id);};
// Q: the quick generator, boxes typed 20 x 25, 2 floors
show('Q0 clean',()=>quick('فيلا فيها مجلس وصالة ومطبخ'));
show('Q1 neighbour floors',()=>quick('نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة'));
show('Q2 sold land',()=>quick('بعت أرض 15 × 20 م واشتريت غيرها، وأبي فيلا فيها مجلس'));
show('Q3 parents bedrooms',()=>quick('فيلا فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا'));
show('Q3b same, row typed 5',()=>quick('فيلا فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا',{rows:[{metric:'room_count',role:'bedroom',expected:'5'}]}));
show('Q4 typed equal',()=>quick('فيلا دورين فيها مجلس وصالة و5 غرف نوم',{rows:[{metric:'room_count',role:'bedroom',expected:'5'}]}));
// F: the decisions panel
for(const b of ['نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وعندنا دورين وفيها مجلس','فيلا على أرض 20 × 25 م، وملحق أخوي 6 × 8 م جنبنا، دورين']){
  show('F review: '+b,()=>{const v=D.reviewBrief(b,{units:'',unitsScope:'total',levels:'2'});return {facts:v.facts,conflict:v.conflict,warnings:v.warnings,questions:v.questions.filter(q=>q.required&&!q.answer).map(q=>q.label)};});
}
// Y: type
for(const [t] of [['نبي فيلا دورين، ونشتغل من البيت مكتب صغير'],['استراحة عائلية فيها مجلس، جنب مستودع أخوي'],['نبي مبنى جنب مدرسة عيالي فيه مجلس وصالة ومطبخ وغرف نوم']])
  show('Y namedType: '+t,()=>({named:B.namedType(t),read:(({type,confident,score})=>({type,confident,score}))(B.readBuildingType(t))}));
// L: plot
const plot=(brief,plot={},req=[{metric:'site_width_m',expected:20,confirmed:true,source:'requested'},{metric:'site_depth_m',expected:25,confirmed:true,source:'requested'},{metric:'level_count',expected:2,confirmed:true,source:'requested'}])=>L.plotPreflight({brief,requirements:req,plot:{streets:[],setbacks_m:{N:null,E:null,S:null,W:null},parking:{placement:'none'},...plot}});
for(const b of ['فيلا دورين فيها مجلس، والجار مخلي ارتداد 9 م من كل الجهات','فيلا دورين فيها مجلس، والمسجد مقابلنا شارع 30 م من الشمال'])
  {show('L briefPlot: '+b,()=>L.briefPlot(b));show('L preflight',()=>{const r=plot(b);return {streets:r?.streets,width:r?.street_width_m,setbacks:r?.setbacks_m,sources:r?.setback_sources};});}
// R: villa boxes
for(const b of ['فيلا دورين فيها مجلس، وغرفة خادمة أهلي صغيرة ما نبي مثلها','فيلا مثل بيت خالي 7 غرف نوم لكن أصغر'])show('R readVilla: '+b,()=>R.readVilla(b));
// T: boxes that give way when folded
show('T folded, home boxes against a reading',()=>T.typedLines('فيلا فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا',{rows:[{metric:'room_count',role:'bedroom',expected:'5'}],dwelling:true},{hidden:true}));
show('T open',()=>T.typedLines('فيلا فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا',{rows:[{metric:'room_count',role:'bedroom',expected:'5'}],dwelling:true},{hidden:false}));
// H: the confirmation's words
const held=await S.designHeld(async()=>({rows:[{label:'عدد الأدوار',shown:'3'}],doubts:[]}),'نبي فيلا، وبيت جارنا 3 أدوار',[{metric:'level_count',expected:3}],{},[]);
console.log('\n# H confirmation\n'+held.lead+' | '+held.items.join('، '));
try{await S.designHeld(async()=>{throw Object.assign(new Error('الارتدادات التي ذكرتها لا تترك مساحة بناء كافية'),{code:'BRIEF_SETBACKS_LEAVE_NO_ROOM'});},'x',[],{quick:true});}catch(e){console.log('\n# H2 quick run, no doubts list\nTHROWS '+e.code);}
