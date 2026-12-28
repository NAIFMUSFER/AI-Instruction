// field_links#1 (audit 25 Dec 2026): «صمّم المشروع بالكامل» sent the land size and the floors of
// step 1 and dropped the other seventeen boxes without a word. Each box he filled now travels as a
// sentence (core/typed-lines.mjs). The server's own readers are asked what they read in them, so a
// wording they do not know fails here.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {typedLines} from '../../public/app/core/typed-lines.mjs';
import {plotCommand} from '../../public/app/core/plot-rules.mjs';
import {readVilla,villaFields,villaProgram,villaRows,villaSummary} from '../../public/app/core/residential-program.mjs';
import {landClashes,typedNote,sentBrief} from '../../public/app/ui/design-start.mjs';

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const python=(code,input)=>JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c','import json,sys\n'+code],{cwd:ROOT,input:JSON.stringify(input),encoding:'utf8',env:{...process.env,PYTHONPATH:ROOT,PYTHONIOENCODING:'utf-8'}}));
// What the server finds of the land's boxes (acs_plot_rules.field_conflicts, by the page's own request).
const land=async(brief,boxes)=>landClashes(async body=>python(`
import acs_designer_workspace as W
command=json.load(sys.stdin)
W.held_rows(command,[])
print(json.dumps({"rows":[],"clashes":W.land_clashes(command)},ensure_ascii=False))`,body),brief,boxes);
// What the review would hold a design of this brief to, as {label: shown} (design_rows: free, no job).
const held=brief=>JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c',`
import json,sys
import acs_designer_workspace as W
rows=W.held_rows({"action":"design_rows","brief":sys.stdin.read(),"as_written":True},[])
print(json.dumps({r["label"]:r["shown"] for r in rows},ensure_ascii=False))`],{cwd:ROOT,input:brief,encoding:'utf8',env:{...process.env,PYTHONPATH:ROOT,PYTHONIOENCODING:'utf-8'}}));
const plot=values=>plotCommand({placement:'front_setback',...values});
const VILLA='فيلا من دورين على أرض 22 × 28 م، فيها صالة ومطبخ.';
const villa={villa:true,guests:'suggest',city:'',bedrooms:'',bathrooms:'',master:'yes',maid:'no',driver:'no'};
const flats={villa:false,guests:'suggest',city:'',units:'',unitsScope:'total',bedrooms:'',bathrooms:'',purpose:'unknown'};

// every box of a villa, as in the finding
const full=typedLines(VILLA,{building:['14','18'],rows:[],
  home:{...villa,bedrooms:'٦',bathrooms:'7',maid:'yes',driver:'yes',guests:'separate',city:'الطائف'},
  plot:plot({streets:['S','W'],streetWidths:{S:'20',W:'15'},front:'S',setbacks:{N:'3',S:'7',E:'2',W:'2.5'},coverage:'50',count:'4',landing:false}),front:'S',place:'pilotis'});
assert.deepEqual(full.clashes,[]);
const said=full.lines.join('\n');
for(const part of ['14','18','6 غرف نوم','7 حمامات','غرفة خادمة','غرفة سائق','مجلس ضيوف مستقل','الطائف','20 م','15 م','50%','4 مواقف','تحت المبنى'])
  assert.ok(said.includes(part),part+' in\n'+said);
const read=held(VILLA+'\n'+said);
assert.equal(read['عدد غرف النوم'],'6');assert.equal(read['عدد الحمامات ودورات المياه'],'7');
assert.equal(read['غرفة الخادمة'],'موجود');assert.equal(read['غرفة السائق'],'موجود');
for(const [label,metres] of [['الارتداد الشمالي',3],['الارتداد الجنوبي',7],['الارتداد الشرقي',2],['الارتداد الغربي',2.5]])assert.equal(read[label],metres+' م على الأقل');
assert.equal(read['عدد المواقف'],'4');assert.equal(read['المدخل الرئيسي'],'الجنوب');
assert.equal(read['أبعاد الأرض'],'22 × 28 م','the building\'s own size is not read as the land');

// a building of flats
const block='عمارة سكنية من 3 أدوار على أرض 22 × 28 م.';
const homes=typedLines(block,{home:{...flats,units:'2',unitsScope:'per_level',bedrooms:'3',bathrooms:'2',purpose:'rental'}}).lines;
assert.deepEqual(homes,['شقتان في كل دور.','في كل شقة 3 غرف نوم ودورتا مياه.','الاستخدام: شقق للتأجير.']);
assert.equal(held(block+'\n'+homes.join('\n'))['الشقق في كل دور'],'2');

// one of each count, in words the readers read
for(const [count,shown] of [['1','1'],['2','2'],['3','3'],['12','12']])
  assert.equal(held(VILLA+'\n'+typedLines(VILLA,{plot:plot({count})}).lines.join('\n'))['عدد المواقف'],shown);
assert.equal(held(VILLA+'\n'+typedLines(VILLA,{home:{...villa,bedrooms:'2',bathrooms:'2'}}).lines.join('\n'))['عدد غرف النوم'],'2');

// a table row: a size, a count, an area
const rows=[{metric:'stated_room_size_m',role:'majlis',expected:'5 × 6'},{metric:'room_count',role:'bedroom',expected:'5'},{metric:'min_space_area_by_role_m2',role:'kitchen',expected:'16'}];
const table=held(VILLA+'\n'+typedLines(VILLA,{rows}).lines.join('\n'));
assert.match(table['مقاس المجلس'],/^5 × 6 م/);assert.equal(table['عدد غرف النوم'],'5');
assert.match(typedLines(VILLA,{rows}).lines.at(-1),/مطبخ.*16/);

// what the description says already is not said twice
const words='فيلا من دورين على أرض 22 × 28 م في الطائف، 6 غرف نوم و7 حمامات وغرفة خادمة ومجلس ضيوف مستقل، شارع من الجنوب بعرض 20 م، ارتداد 7 م من الجنوب.';
assert.deepEqual(typedLines(words,{rows:[{metric:'room_count',role:'bedroom',expected:'6'}],home:{...villa,bedrooms:'6',bathrooms:'7',maid:'yes',guests:'separate',city:'الطائف'},
  plot:plot({streets:['S'],streetWidths:{S:'20'},front:'S',setbacks:{S:'7'}}),front:'S'}),{lines:[],same:['المجموع 6 غرف نوم.','المجموع 7 حمامات ودورات مياه.','غرفة خادمة.','مجلس ضيوف مستقل.','المدينة: الطائف.','ارتداد 7 م من الجنوب.'],clashes:[],left:[],unused:[]});
// A value he typed that his words say too is his entry all the same: named to the server beside the
// sentences sent, so that the plan is held to it (it was only asked about, as if a machine had read it).
const heldBy=(brief,boxes)=>{const t=typedLines(brief,boxes);assert.deepEqual([t.lines,t.clashes],[[],[]],brief);
  return python(`
import acs_agent_designer as D
c=json.load(sys.stdin)
print(json.dumps([[r["metric"],r.get("family") or r.get("key") or "",r["expected"]] for r in D.requirements_for(None,[],c["brief"],c["typed"]) if r["source_id"]=="brief:form"],ensure_ascii=False))`,{brief,typed:t.same});};
for(const [brief,boxes,row] of [
  [VILLA+' 5 غرف نوم.',{home:{...villa,bedrooms:'5'}},['stated_room_count','bedroom',5]],
  [VILLA+' ست غرف نوم.',{rows:[{metric:'room_count',role:'bedroom',expected:'6'}]},['stated_room_count','bedroom',6]],
  [VILLA+' اربع دورات مياه.',{home:{...villa,bathrooms:'4'}},['stated_room_count','bathroom',4]],
  [VILLA+' غرفة عاملة منزلية.',{home:{...villa,maid:'yes'}},['stated_space_present','maid_room',1]],
  [VILLA+' بدون مجلس.',{home:{...villa,guests:'none'}},['stated_space_absent','majlis',0]],
  [VILLA+' المجلس 6 × 5 م.',{rows:[{metric:'stated_room_size_m',role:'majlis',expected:'6 × 5'}]},['stated_room_size_m','majlis',30]],
  [VILLA+' مع 4 مواقف سيارات.',{plot:plot({count:'4'})},['stated_parking_count','',4]],
  [VILLA+' شارع من الجنوب وشارع من الغرب والمدخل من الغرب.',{plot:plot({streets:['S','W'],front:'W'}),front:'W'},['stated_entrance_side','','W']],
  ['عمارة سكنية من 3 أدوار، شقتان في كل دور.',{home:{...flats,units:'2',unitsScope:'per_level'}},['stated_units_per_level','',2]],
  ['مستودع فيه 3 أرصفة تحميل.',{rows:[{metric:'dock_count',expected:'3'}],dwelling:false,away:true},['stated_dock_count','',3]],
])assert.deepEqual(heldBy(brief,boxes),[row],brief);
// One the page filled from his words by itself is a reading of them until he touches it; so is a
// table row of an earlier version. And the rooms' boxes off the page name nothing.
for(const [brief,boxes] of [
  [VILLA+' 5 غرف نوم وغرفة سائق.',{home:{...villa,bedrooms:'5',driver:'yes',read:['bedrooms','driver']}}],
  [VILLA+' 5 غرف نوم.',{rows:[{metric:'room_count',role:'bedroom',expected:'5',read:true}]}],
  [VILLA+' 5 غرف نوم.',{home:{...villa,bedrooms:'5'},away:true}],
])assert.deepEqual(typedLines(brief,boxes).same,[],brief);
// nothing typed, nothing said
assert.deepEqual(typedLines(VILLA,{building:['',''],rows:[],home:villa,plot:plot({})}),{lines:[],same:[],clashes:[],left:[],unused:[]});

// a box that says otherwise is asked about, both values named (field_links#2 on this route)
const smaller={home:{...villa,bedrooms:'4'},plot:plot({streets:['S'],streetWidths:{S:'20'},setbacks:{S:'3'}})};
const other=typedLines(words,smaller,{land:await land(words,smaller)});
assert.equal(other.clashes.length,2);
assert.match(other.clashes[0],/غرف النوم.*6.*4/);assert.match(other.clashes[1],/ارتداد الجنوب.*7 م.*3 م/);
// a larger setback meets the words: no question
const larger={plot:plot({streets:['S'],streetWidths:{S:'20'},setbacks:{S:'8'}})};
assert.deepEqual(typedLines(words,larger,{land:await land(words,larger)}),{lines:['ارتداد 8 م من الجنوب.'],same:[],clashes:[],left:[],unused:[]});
// a box he cannot see now gives way to his words, and is named
const folded=typedLines(words,{home:{...villa,bedrooms:'4',driver:'yes'}},{hidden:true});
assert.deepEqual(folded,{lines:['غرفة سائق.'],same:[],clashes:[],left:['غرف النوم'],unused:[]});
assert.match(typedNote(folded),/أضفنا إلى وصفك.*غرفة سائق\..*وأخذنا بوصفك لا بالخانة في غرف النوم\./);
assert.equal(typedNote({lines:[],left:[]}),'');

// Every box of the land the server finds against the words is asked about on the page, both values
// named; out of his sight it is left out and named.
const {conflicts}=createRequire(import.meta.url)('./fixtures/plot_rules/brief_plot.json');
for(const c of conflicts){
  const boxes={plot:{setbacks_m:{},streets:[],...c.plot},front:c.front||''},found=await land(c.brief,boxes);
  assert.deepEqual(found.map(f=>[f.box,f.label,f.said,f.typed]),c.says,c.brief);
  const shown=typedLines(c.brief,boxes,{land:found}),away=typedLines(c.brief,{...boxes,away:true},{land:found});
  assert.deepEqual(shown.clashes,c.says.map(([,label,said,typed])=>'تعارض بين الوصف والحقول في '+label+': الوصف يذكر '+said+' والحقل '+typed+'. صحّح أحدهما قبل التصميم.'));
  assert.deepEqual([away.clashes,away.left],[[],c.says.map(([,label])=>label)],c.brief);
}
assert.deepEqual(await landClashes(async()=>{throw new Error('offline');},'فيلا',{plot:plot({count:'1'})}),[]);
assert.deepEqual(await landClashes(async()=>assert.fail('nothing to ask'),'',{plot:plot({count:'1'})}),[]);

// The boxes of the rooms, against the words: asked about, or left out by name out of his sight.
const LAND='فيلا دورين على أرض 20 × 30 م';
for(const [brief,boxes,label,said,typed] of [
  [LAND+'، غرفة نوم رئيسية بحمامها.',{home:{...villa,master:'no'}},'الحمام الخاص',/بحمامها/,/بدون حمام خاص/],
  [LAND+'، ماستر بحمام خاص و3 غرف نوم.',{home:{...villa,master:'no'}},'الحمام الخاص',/ماستر بحمام/,/بدون حمام خاص/],
  [LAND+'، 4 غرف نوم، كل غرفة نوم بحمام خاص.',{home:{...villa,master:'no'}},'الحمام الخاص',/4 من غرف النوم بحمام خاص/,/بدون حمام خاص/],
  [LAND+'، المجموع 4 غرف نوم و5 حمامات. كل غرفة نوم بحمام خاص.',{home:{...villa,master:'n:2'}},'الحمام الخاص',/كل غرفة نوم بحمام خاص/,/^«2 من غرف النوم/],
  [LAND+'، بدون غرفة سائق.',{home:{...villa,driver:'yes'}},'غرفة سائق',/بدون غرفة سائق/,/غرفة سائق/],
  [LAND+'، بدون غرفة خادمة.',{home:{...villa,maid:'yes'}},'غرفة خادمة',/بدون غرفة خادمة/,/غرفة خادمة/],
  [LAND+' مع مجلس ضيوف مستقل.',{home:{...villa,guests:'none'}},'مجلس الضيوف',/مجلس مستقل/,/بدون مجلس/],
  [LAND+' بدون مجلس ضيوف مستقل.',{home:{...villa,guests:'separate'}},'مجلس الضيوف',/بدون مجلس/,/مجلس ضيوف مستقل/],
  [LAND+' في الطائف.',{home:{...villa,city:'جدة'}},'المدينة',/الطائف/,/جدة/],
  [LAND+'، المجلس 5.75 × 5.50 م.',{rows:[{metric:'stated_room_size_m',role:'majlis',expected:'4 × 5'}]},'مقاس المجلس',/5\.75 × 5\.5/,/4 × 5/],
  [LAND+' والمواقف في القبو.',{plot:plot({}),place:'front_setback'},'مكان المواقف',/في القبو/,/أمام المبنى/],
  ['عمارة سكنية 3 أدوار على أرض 20 × 30 م، كل شقة 3 غرف نوم وحمامين.',{home:{...flats,bathrooms:'1'}},'دورات المياه في الشقة',/2/,/1/],
  // a bound of his words, and a box beyond it
  [LAND+'، ٤ غرف نوم على الأقل.',{home:{...villa,bedrooms:'3'}},'غرف النوم',/^4 على الأقل$/,/^3$/],
  [LAND+'، 4 غرف نوم لا تزيد عن 5.',{home:{...villa,bedrooms:'6'}},'غرف النوم',/^من 4 إلى 5$/,/^6$/],
  [LAND+' بدون مجلس، وبدون مجلس نساء.',{home:{...villa,guests:'separate'}},'مجلس الضيوف',/بدون مجلس/,/مجلس ضيوف مستقل/],
  [LAND+' في الأحساء الهفوف.',{home:{...villa,city:'المبرز'}},'المدينة',/الأحساء/,/المبرز/],
]){
  const shown=typedLines(brief,boxes),gone=typedLines(brief,{rows:[],...boxes},{hidden:true});
  assert.equal(shown.clashes.length,1,brief);
  const m=new RegExp('^تعارض بين الوصف والحقول في '+label+': الوصف يذكر (.*) والحقل (.*)\\. صحّح أحدهما قبل التصميم\\.$').exec(shown.clashes[0]);
  assert.ok(m,shown.clashes[0]);assert.match(m[1],said);assert.match(m[2],typed);
  assert.equal(shown.lines.length,1,'the box still travels when he starts all the same: '+brief);
  assert.deepEqual(gone,{lines:[],same:[],clashes:[],left:[label],unused:[]});
}
// Not against the words: the same thing said, more than the master's own bath, a second room of its
// kind, a city with its district, and the boxes as they open.
for(const [brief,boxes] of [
  [LAND+'، غرفة نوم رئيسية بحمامها.',{home:{...villa,master:'all'}}],
  [LAND+'، 4 غرف نوم، كل غرفة نوم بحمام خاص.',{home:villa}],
  [LAND+'، 4 غرف نوم، كل غرفة نوم بحمام خاص.',{home:{...villa,bedrooms:'4',master:'all'}}],
  [LAND+'، 4 غرف نوم وكل غرفة بحمامها.',{home:{...villa,bedrooms:'4',master:'n:4'}}],
  [LAND+'، غرفة نوم 4 × 5 م وغرفة نوم 3 × 4 م.',{rows:[{metric:'stated_room_size_m',role:'bedroom',expected:'4 × 4'}]}],
  [LAND+' في جدة.',{home:{...villa,city:'جدة، حي الشاطئ'}}],
  [LAND+' بدون غرفة خادمة وبدون غرفة سائق.',{home:villa}],
  [LAND+' بدون قبو.',{plot:plot({}),place:'none'}],
  // his words give the least or the most, and the box keeps to it
  [LAND+'، ٤ غرف نوم على الأقل.',{home:{...villa,bedrooms:'5'}}],
  [LAND+'، لا تقل عن 4 غرف نوم.',{home:{...villa,bedrooms:'5'}}],
  [LAND+'، 4 غرف نوم لا تزيد عن 5.',{home:{...villa,bedrooms:'5'}}],
  [LAND+'، 5 غرف نوم كحد أقصى.',{home:{...villa,bedrooms:'4'}}],
  [LAND+'، 3 حمامات على الأقل.',{home:{...villa,bathrooms:'5'}}],
  ['عمارة سكنية 3 أدوار على أرض 20 × 30 م، كل شقة 3 غرف نوم على الأقل.',{home:{...flats,bedrooms:'4'}}],
  // two names of one place, and another majlis than the guests'
  [LAND+' في الأحساء الهفوف.',{home:{...villa,city:'الهفوف'}}],
  [LAND+' بدون مجلس نساء، مجلس رجال فقط.',{home:{...villa,guests:'separate'}}],
  [LAND+' بدون مجلس في الدور الأول.',{home:{...villa,guests:'separate'}}],
])assert.deepEqual(typedLines(brief,boxes).clashes,[],brief);
assert.deepEqual(typedLines(LAND+' بدون قبو.',{plot:plot({}),place:'none'}).lines,['المواقف لا تُرسم في هذا المقترح.']);

// The flats of a building whose storeys do not all hold flats: parking or shops below, one flat in
// the annex, a storey of its own. «كل دور» was multiplied by every storey, so a correct total was
// asked about, and the quick generator stopped at it (second check, 26 Dec).
const flatBox=(brief,units,unitsScope='total',more={})=>typedLines(brief,{home:{...flats,units:String(units),unitsScope},...more});
const PARKED_BELOW='عمارة سكنية 4 أدوار على أرض 20 × 25 م، الدور الأرضي مواقف وشقتين في كل دور من الأدوار الثلاثة العلوية.',
  PARKED_AND_TOTAL='عمارة 4 أدوار، الأرضي مواقف، وفوقه ثلاثة أدوار في كل دور شقتين، المجموع 6 شقق.',
  SHOPS_BELOW='عمارة تجارية سكنية 4 أدوار، الأرضي محلات، والأدوار المتكررة كل دور شقتين.',
  ANNEX='عمارة 3 أدوار وملحق، كل دور 3 شقق والملحق شقة واحدة',
  TWO_STOREYS='عمارة 3 أدوار على أرض 20 × 25 م، دورين كل دور شقتين والأرضي شقة واحدة كبيرة.',
  EVERY_STOREY='عمارة سكنية 3 أدوار كل دور شقتين.',WHOLE='عمارة 6 شقق على 3 أدوار.',EACH='عمارة 3 أدوار، الأرضي شقة والأول شقتين والثاني شقتين.';
for(const [brief,units,scope='total'] of [[PARKED_BELOW,6],[PARKED_BELOW,2,'per_level'],[PARKED_AND_TOTAL,6],[PARKED_AND_TOTAL,2,'per_level'],[SHOPS_BELOW,6],
  [ANNEX+'، 10 شقق.',10],[ANNEX+'.',10],[ANNEX+'.',9],[TWO_STOREYS,5],['عمارة أرضي مواقف و3 أدوار كل دور شقتين.',6],['عمارة 5 أدوار، 4 شقق في كل دور متكرر والأرضي تجاري.',16],
  ['عمارة 4 أدوار مع قبو للمواقف، كل دور شقتين.',8],['عمارة 4 أدوار منها البيسمنت، كل دور شقتين.',6],['عمارة 3 أدوار، الدور الأول 3 شقق.',7],['عمارة 4 شقق على الأقل.',6],['عمارة سكنية من 3 أدوار، كل شقة 3 غرف نوم.',6],
  [EVERY_STOREY,6],[WHOLE,2,'per_level'],[EACH,5]])
  assert.deepEqual(flatBox(brief,units,scope).clashes,[],brief+' '+units);
// He chose to park under the building: its ground storey holds no flats.
assert.deepEqual(flatBox('عمارة 4 أدوار كل دور شقتين.',6,'total',{plot:plot({}),place:'pilotis'}).clashes,[]);
// A number his words do not allow is still asked about, both named, as they are said in the object.
for(const [brief,units,scope,said,typed] of [[PARKED_BELOW,8,'total','شقتين في كل دور','8 شقق في المبنى كله'],[PARKED_AND_TOTAL,7,'total','6 شقق في المبنى كله','7 شقق في المبنى كله'],
  [ANNEX+'.',12,'total','3 شقق في كل دور','12 شقة في المبنى كله'],[TWO_STOREYS,8,'total','شقتين في كل دور','8 شقق في المبنى كله'],[EVERY_STOREY,4,'total','شقتين في كل دور','4 شقق في المبنى كله'],
  [EVERY_STOREY,3,'per_level','شقتين في كل دور','3 شقق في كل دور'],[WHOLE,8,'total','6 شقق في المبنى كله','8 شقق في المبنى كله'],[WHOLE,3,'per_level','6 شقق في المبنى كله','3 شقق في كل دور'],
  [EACH,6,'total','5 شقق في المبنى كله','6 شقق في المبنى كله'],['عمارة 4 شقق على الأقل.',2,'total','4 شقق على الأقل في المبنى كله','شقتين في المبنى كله']])
  assert.deepEqual(flatBox(brief,units,scope).clashes,['تعارض بين الوصف والحقول في عدد الشقق: الوصف يذكر '+said+' والحقل '+typed+'. صحّح أحدهما قبل التصميم.'],brief);

// Counts in the words Arabic says them in, still read by the review.
for(const [boxes,line,label,shown] of [
  [{plot:plot({count:'1'})},'موقف واحد للسيارات.','عدد المواقف','1'],
  [{home:{...villa,bedrooms:'1'}},'المجموع غرفة نوم واحدة.','عدد غرف النوم','1'],
  [{home:{...villa,bathrooms:'1'}},'المجموع حمام واحد.','عدد الحمامات ودورات المياه','1'],
  [{home:{...villa,bathrooms:'12'}},'المجموع 12 حمامًا ودورة مياه.','عدد الحمامات ودورات المياه','12'],
]){
  const lines=typedLines(VILLA,boxes).lines;
  assert.ok(lines.includes(line),lines.join(' '));assert.equal(held(VILLA+'\n'+lines.join('\n'))[label],shown,line);
}
// «4 غرف نوم على الأقل» and five in the box: the review holds the design to five.
const five=LAND+'، ٤ غرف نوم على الأقل.';
assert.equal(held(five+'\n'+typedLines(five,{home:{...villa,bedrooms:'5'}}).lines.join('\n'))['عدد غرف النوم'],'5');

// A plan he uploaded takes the land and the rooms off the page: what he typed there travels all the
// same, and the rows still on the page are asked about as before.
const uploaded=typedLines(words,{rows:[{metric:'room_count',role:'bedroom',expected:'4'}],home:{...villa,bathrooms:'5',driver:'yes'},plot:plot({setbacks:{S:'8'}}),away:true});
assert.deepEqual(uploaded.lines,['المجموع 4 غرف نوم.','غرفة سائق.','ارتداد 8 م من الجنوب.']);
assert.equal(uploaded.clashes.length,1);assert.deepEqual(uploaded.left,['الحمامات ودورات المياه']);

// A building that is no home takes them off the page too: 40 m of street, 10 m of setback, 50% and 8
// places typed before «مستودع» was pressed went nowhere and nothing said so (second check, 26 Dec).
// The land is the same land; the rooms of a home are named, and not sent.
const STORE='مستودع على أرض 60 × 80 م بارتفاع صافٍ 10 م مع رصيفي تحميل ومكتب صغير.';
const store={home:{city:'الدمام'},homes:[{...flats,units:'8',guests:'separate'},{...villa,driver:'yes'}],dwelling:false,away:true,
  plot:plot({streets:['N'],streetWidths:{N:'40'},setbacks:{N:'10'},coverage:'50',count:'8',landing:true})};
const sent=typedLines(STORE,store,{land:await land(STORE,store)});
assert.deepEqual(sent,{lines:['المدينة: الدمام.','شارع من الشمال بعرض 40 م.','ارتداد 10 م من الشمال.','نسبة البناء لا تزيد على 50% من مساحة الأرض.','8 مواقف سيارات.'],same:[],clashes:[],left:[],
  unused:['مدخل كل شقة من بسطة الدرج مباشرة.','8 شقق في المبنى كله.','مجلس ضيوف مستقل.','غرفة سائق.']});
const kept=held(STORE+'\n'+sent.lines.join('\n'));
assert.equal(kept['الارتداد الشمالي'],'10 م على الأقل');assert.equal(kept['عدد المواقف'],'8');
const note=typedNote({...sent,unread:['عرض شارع الشرق «400»']});
for(const l of [...sent.lines,...sent.unused,'لا تخص نوع مبناك','عرض شارع الشرق «400»'])assert.ok(note.includes(l),l+' in '+note);
assert.match(typedNote({unused:['غرفة سائق.']}),/^لم نُدخل خانات لا تخص نوع مبناك: غرفة سائق\. اكتبها في وصفك إن أردتها\.$/);
// the quick reading of his own plan takes nothing of them, and says so
assert.match(typedNote(sent,true),/^لا تدخل خانات الأرض والغرف مع مخططك المرفوع، فلم نأخذ منها: .*نسبة البناء.*غرفة سائق/);assert.equal(typedNote({lines:[]},true),'');
// his words win over a box out of his sight, which is named
const HALF=STORE+' نسبة البناء 60%.',half={...store,plot:plot({coverage:'70'}),homes:[]};
assert.deepEqual(typedLines(HALF,half,{land:await land(HALF,half)}),{lines:['المدينة: الدمام.'],same:[],clashes:[],left:['نسبة البناء'],unused:[]});
// the flats typed, then «فيلا» written: the villa's boxes take their place on the page
assert.deepEqual(typedLines(VILLA,{home:villa,homes:[{...flats,units:'8'}]}),{lines:[],same:[],clashes:[],left:[],unused:['8 شقق في المبنى كله.']});
assert.deepEqual(typedLines('عمارة 8 شقق.',{home:{city:''},homes:[{...flats,units:'8'}],dwelling:false,away:true}).unused,[],'what his words say is not named');

// A second device (checker, 25 Dec): only the bathrooms typed, and the finished design read back there
// as «بدون حمام خاص، بدون خادمة، بدون سائق», sent with the next design. The boxes of the quick
// generator are read back from its own line alone; a full design's sentences are words like any other.
const first=[VILLA,...typedLines(VILLA,{home:{...villa,bathrooms:'5'}}).lines].join('\n');
const requirements=[{metric:'room_count',role:'bathroom',expected:5}];
assert.equal(villaFields(first,requirements),null);
assert.equal(villaFields(VILLA+'\nبرنامج الفيلا: المجموع 5 حمامات.',requirements),null);
const there=readVilla(first);
assert.deepEqual(typedLines(first,{home:{read:['bedrooms','bathrooms','master','maid','driver'],...villa,bedrooms:String(there.bedrooms??''),bathrooms:String(there.bathrooms??''),master:there.master||'yes',maid:there.maid||'no',driver:there.driver||'no'}}),{lines:[],same:[],clashes:[],left:[],unused:[]});
const quick=villaProgram({bedrooms:'4',bathrooms:'6',master:'no',maid:'yes',driver:'no'});
assert.deepEqual(villaFields('فيلا\nبرنامج الفيلا: '+villaSummary(quick)+'\nالمدينة: جدة.',villaRows(quick)),{bedrooms:4,master:'no',bathrooms:6,maid:'yes',driver:'no'});

// the lines go after the brief the rows' evidence was measured in
assert.equal(sentBrief({brief:'فيلا\nعدد الأدوار: 2',requirements:[{}]},'فيلا','فيلا',['غرفة سائق.']),'فيلا\nعدد الأدوار: 2\nغرفة سائق.');
assert.equal(sentBrief({brief:'فيلا',requirements:[]},'فيلا','فيلا',['غرفة سائق.']),'فيلا\nغرفة سائق.');
console.log('TYPED LINES: passed');
