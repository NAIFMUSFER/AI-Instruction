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
  plot:plot({streets:['S'],streetWidths:{S:'20'},front:'S',setbacks:{S:'7'}}),front:'S'}),{lines:[],clashes:[],left:[]});
// nothing typed, nothing said
assert.deepEqual(typedLines(VILLA,{building:['',''],rows:[],home:villa,plot:plot({})}),{lines:[],clashes:[],left:[]});

// a box that says otherwise is asked about, both values named (field_links#2 on this route)
const smaller={home:{...villa,bedrooms:'4'},plot:plot({streets:['S'],streetWidths:{S:'20'},setbacks:{S:'3'}})};
const other=typedLines(words,smaller,{land:await land(words,smaller)});
assert.equal(other.clashes.length,2);
assert.match(other.clashes[0],/غرف النوم.*6.*4/);assert.match(other.clashes[1],/ارتداد الجنوب.*7 م.*3 م/);
// a larger setback meets the words: no question
const larger={plot:plot({streets:['S'],streetWidths:{S:'20'},setbacks:{S:'8'}})};
assert.deepEqual(typedLines(words,larger,{land:await land(words,larger)}),{lines:['ارتداد 8 م من الجنوب.'],clashes:[],left:[]});
// a box he cannot see now gives way to his words, and is named
const folded=typedLines(words,{home:{...villa,bedrooms:'4',driver:'yes'}},{hidden:true});
assert.deepEqual(folded,{lines:['غرفة سائق.'],clashes:[],left:['غرف النوم']});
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
]){
  const shown=typedLines(brief,boxes),gone=typedLines(brief,{rows:[],...boxes},{hidden:true});
  assert.equal(shown.clashes.length,1,brief);
  const m=new RegExp('^تعارض بين الوصف والحقول في '+label+': الوصف يذكر (.*) والحقل (.*)\\. صحّح أحدهما قبل التصميم\\.$').exec(shown.clashes[0]);
  assert.ok(m,shown.clashes[0]);assert.match(m[1],said);assert.match(m[2],typed);
  assert.equal(shown.lines.length,1,'the box still travels when he starts all the same: '+brief);
  assert.deepEqual(gone,{lines:[],clashes:[],left:[label]});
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
])assert.deepEqual(typedLines(brief,boxes).clashes,[],brief);
assert.deepEqual(typedLines(LAND+' بدون قبو.',{plot:plot({}),place:'none'}).lines,['المواقف لا تُرسم في هذا المقترح.']);

// A plan he uploaded takes the land and the rooms off the page: what he typed there travels all the
// same, and the rows still on the page are asked about as before.
const uploaded=typedLines(words,{rows:[{metric:'room_count',role:'bedroom',expected:'4'}],home:{...villa,bathrooms:'5',driver:'yes'},plot:plot({setbacks:{S:'8'}}),away:true});
assert.deepEqual(uploaded.lines,['المجموع 4 غرف نوم.','غرفة سائق.','ارتداد 8 م من الجنوب.']);
assert.equal(uploaded.clashes.length,1);assert.deepEqual(uploaded.left,['الحمامات ودورات المياه']);

// A second device (checker, 25 Dec): only the bathrooms typed, and the finished design read back there
// as «بدون حمام خاص، بدون خادمة، بدون سائق», sent with the next design. The boxes of the quick
// generator are read back from its own line alone; a full design's sentences are words like any other.
const first=[VILLA,...typedLines(VILLA,{home:{...villa,bathrooms:'5'}}).lines].join('\n');
const requirements=[{metric:'room_count',role:'bathroom',expected:5}];
assert.equal(villaFields(first,requirements),null);
assert.equal(villaFields(VILLA+'\nبرنامج الفيلا: المجموع 5 حمامات.',requirements),null);
const there=readVilla(first);
assert.deepEqual(typedLines(first,{home:{...villa,bedrooms:String(there.bedrooms??''),bathrooms:String(there.bathrooms??''),master:there.master||'yes',maid:there.maid||'no',driver:there.driver||'no'}}),{lines:[],clashes:[],left:[]});
const quick=villaProgram({bedrooms:'4',bathrooms:'6',master:'no',maid:'yes',driver:'no'});
assert.deepEqual(villaFields('فيلا\nبرنامج الفيلا: '+villaSummary(quick)+'\nالمدينة: جدة.',villaRows(quick)),{bedrooms:4,master:'no',bathrooms:6,maid:'yes',driver:'no'});

// the lines go after the brief the rows' evidence was measured in
assert.equal(sentBrief({brief:'فيلا\nعدد الأدوار: 2',requirements:[{}]},'فيلا','فيلا',['غرفة سائق.']),'فيلا\nعدد الأدوار: 2\nغرفة سائق.');
assert.equal(sentBrief({brief:'فيلا',requirements:[]},'فيلا','فيلا',['غرفة سائق.']),'فيلا\nغرفة سائق.');
console.log('TYPED LINES: passed');
