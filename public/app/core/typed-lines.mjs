// What step 1's boxes say beyond the description, as the plain sentences a full design is sent with.
// «صمّم المشروع بالكامل» sent the land's size and the floors and dropped every other box without a
// word (audit 25 Dec 2026, field_links#1). Each sentence is worded so that the server's own readers
// read it (tests/remediation/test_typed_lines.mjs asks them).
//
// A box that says otherwise than his words is a question (``clashes``), as the land's size is
// (buildStatedProgram). One he can not see now gives way to his words, and is named (``left``).
// The land's boxes are compared by the server alone (acs_plot_rules.field_conflicts, asked for by
// ui/design-start.mjs landClashes): ``land`` is its answer.
import {analyzeBrief,entranceSides,flatRooms,normalizeNumberText,parseSize,requirementLabel,roomSizes,ruledOutWords,SIZE_LABELS,SIZE_METRIC,sizeSides} from './brief-program.mjs';
import {bathroomsText,bedroomsText,masterBathWords,readCity,readGuests,readParkingPlace,readResidential,readVilla} from './residential-program.mjs';
import {allowedRooms,flatsAgainst} from './said-counts.mjs';
import {briefStreets,SIDE_AR,SIDES} from './plot-rules.mjs';
import {roleName} from './plan-labels.mjs';

const num=v=>{const s=normalizeNumberText(String(v??''));return /^[0-9]+(?:\.[0-9]+)?$/.test(s)?Number(s):null;};
const counted=(n,one,two,few,many)=>n===1?one:n===2?two:n>=3&&n<=10?n+' '+few:n+' '+many;
const quoted=text=>text?'«'+text+'»':'';
const flats=(n,two='شقتان')=>counted(n,'شقة واحدة',two,'شقق','شقة');
const flatBeds=n=>counted(n,'غرفة نوم واحدة','غرفتا نوم','غرف نوم','غرفة نوم');
const flatBaths=n=>counted(n,'دورة مياه واحدة','دورتا مياه','دورات مياه','دورة مياه');
const PARKED={0:'بدون مواقف سيارات',1:'موقف واحد للسيارات',2:'موقفان للسيارات'};
const parked=n=>PARKED[n]||n+(n<=10?' مواقف سيارات':' موقف سيارات');
const totals={bedroom:n=>'المجموع '+bedroomsText(n),bathroom:n=>'المجموع '+bathroomsText(n)};
const TOTAL_LABEL={bedroom:'غرف النوم',bathroom:'الحمامات ودورات المياه'};
const ROOMS={living:['صالة واحدة','صالتان','صالات','صالة'],kitchen:['مطبخ واحد','مطبخان','مطابخ','مطبخًا'],office:['مكتب واحد','مكتبان','مكاتب','مكتبًا'],majlis:['مجلس واحد','مجلسان','مجالس','مجلسًا'],
  elevator:['مصعد واحد','مصعدان','مصاعد','مصعدًا'],maid_room:['غرفة خادمة','غرفتا خادمات','غرف خادمات','غرفة خادمة'],driver_room:['غرفة سائق','غرفتا سائقين','غرف سائقين','غرفة سائق']};
const PLACE={front_setback:'أمام المبنى',pilotis:'تحت المبنى',none:'لا تُرسم في هذا المقترح'},PLACE_SAID={pilotis:'تحت المبنى',none:'في القبو'};
const GUESTS={separate:'مجلس ضيوف مستقل',none:'بدون مجلس ضيوف مستقل'},GUESTS_SAID={separate:'مجلس مستقل',none:'بدون مجلس'};
// «كل غرف النوم بحمام خاص»، «3 من غرف النوم …»: the choice of «جناح رئيسي بحمام خاص» as words.
const suites=m=>m==='all'?'كل غرفة نوم بحمام خاص':/^n:[0-9]+$/.test(m||'')?m.slice(2)+' من غرف النوم بحمام خاص':m==='no'?'بدون حمام خاص لغرفة النوم الرئيسية':null;
const sizeWords=(sides,centre)=>sides[0]+' × '+sides[1]+' م'+(centre?' على محاور الجدران':'');
const place=text=>text.replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/\s+/g,' ').trim();

export const clashText=(label,said,typed,before='التصميم')=>'تعارض بين الوصف والحقول في '+label+': الوصف يذكر '+said+' والحقل '+typed+'. صحّح أحدهما قبل '+before+'.';

// text: his description. boxes: what step 1 holds beyond it.
//   building: [width, depth] as typed. rows: the table's [{metric, role, expected}].
//   home: the rooms' boxes (ui/residential-options.mjs boxes()). plot, front, place: the land's
//   (ui/plot-rules.mjs boxes()). away: the rooms' and the land's boxes are off the page (an uploaded
//   plan, a building that is no home). homes: the rooms' boxes this kind of building has no use for;
//   dwelling: it is a home. A row's ``read`` and home.read (names of its boxes): the page filled them
//   from his words by itself, so they are a reading and not his entry.
// hidden: none of the boxes is on the page now. before: what the clash is said ahead of.
// {lines, same, clashes, left, unused}: the sentences to send; those of the values he typed that his words
// say as well (not sent again, but named to the server: what he typed is held, not asked about); the
// questions; the names of the boxes that gave way to his words; and what the boxes of another kind of
// building held (said, never sent).
export function typedLines(text,{building=[],rows=[],home=null,homes=[],plot=null,front='',place:parking='',away=false,dwelling=true}={},{hidden=false,before='التصميم',land=[]}={}){
  text=String(text??'');
  const lines=[],same=[],clashes=[],left=[],unused=[],asked=new Set(),line=s=>lines.push(s+'.');
  // One box: what the words say of it (or '' when they do not), what it holds, its sentence.
  // A number the words allow («4 غرف نوم على الأقل» and five) is said beside them, never asked about.
  const against=(label,said,typed,out)=>{
    if(out){if(!left.includes(label))left.push(label);return false;}
    clashes.push(clashText(label,said,typed,before));return true;
  };
  // equal: his words say the value too. read: the box only follows his words.
  const box=(label,said,typed,say,equal=false,out=hidden||away,read=false)=>{
    if(equal){if(!read){const from=lines.length;say();same.push(...lines.splice(from));}return;}
    if(said==null||said==='')return say();
    if(!against(label,String(said),String(typed),out))return;
    const from=lines.length;say();lines.slice(from).forEach(l=>asked.add(l));
  };
  let read=[];try{read=text.trim()?analyzeBrief(text).candidates:[];}catch(e){}
  // The one value the words give of a requirement, or null.
  const stated=(metric,role='',any=false)=>{
    const found=[...new Set(read.filter(c=>c.metric===metric&&(c.role||'')===role&&(any||c.source==='requested')).map(c=>c.expected))];
    return found.length===1?found[0]:null;
  };
  const totalSaid=kind=>stated('room_count',kind)??readVilla(text)[kind==='bedroom'?'bedrooms':'bathrooms']??null;
  const rooms=(label,kind,said,n,say,out,read)=>{const w=allowedRooms(text,kind,said);box(label,w&&(n<w.lo||n>w.hi)?w.shown:'',n,say,said===n,out,read);};
  const total=(kind,n,out,read)=>rooms(TOTAL_LABEL[kind],kind,totalSaid(kind),n,()=>line(totals[kind](n)),out,read);
  const sizes=roomSizes(text);

  // the building's own size, beside the land's
  const [wide,deep]=building.map(num);
  const sides=[['عرض المبنى',wide,'building_width_m'],['عمق المبنى',deep,'building_depth_m']].filter(([,v])=>v>0).filter(([label,v,metric])=>{
    const said=stated(metric,'',true);
    if(said!=null&&Math.abs(said-v)<=1e-8)same.push(label+' '+v+' م.');
    return said==null||(Math.abs(said-v)>1e-8&&against(label+' (م)',said+' م',v+' م',hidden));
  });
  if(sides.length)line(sides.map(([label,v],i)=>(i?'و':'')+label+' '+v+' م').join(' '));

  // the table: its rows stay on the page beside an uploaded plan
  for(const row of rows){
    const {metric}=row,role=String(row.role||'').trim(),name=SIZE_LABELS[role]||roleName(role)||role,n=num(row.expected);
    const plain=requirementLabel({metric}),of=requirementLabel({metric,...(role?{role}:{})});
    const label=metric==='room_count_per_unit'&&!/^[^a-z]*$/i.test(of)?name+' في كل شقة':role&&of===plain?plain+' — '+name:of;
    if(metric===SIZE_METRIC){
      const size=parseSize(row.expected);
      if(!size){if(String(row.expected||'').trim())line('مقاس '+name+': '+String(row.expected).trim());continue;}
      const centre=size.basis==='centreline',said=sizes.filter(r=>r.role===role),one=said.length===1?said[0]:null;
      const meets=r=>{const asked=sizeSides(r).sort((a,b)=>a-b),typed=[...size.sides].sort((a,b)=>a-b);
        return (r.basis==='centreline')===centre&&asked.every((v,i)=>r.bound==='min'?typed[i]>=v-1e-8:Math.abs(typed[i]-v)<1e-8);};
      // Two rooms of a kind with two sizes («غرفة نوم 4 × 5 م وغرفة نوم 3 × 4 م»): the row may be a third.
      box('مقاس '+name,one&&!meets(one)?quoted((one.bound==='min'?'لا يقل عن ':'')+sizeWords(sizeSides(one),one.basis==='centreline')):'',quoted(sizeWords(size.sides,centre)),
        ()=>line(name+' '+sizeWords(size.sides,centre)),said.some(r=>meets(r)&&r.bound!=='min'),hidden,row.read);
      continue;
    }
    if(n==null){if(String(row.expected??'').trim())line(label+': '+String(row.expected).trim());continue;}
    if(metric==='room_count'&&totals[role]){total(role,n,hidden,row.read);continue;}
    const said=stated(metric,role)??(metric==='room_count_per_unit'?flatRooms(text).find(c=>c.role===role)?.expected:null)??null;
    const say=metric==='room_count'&&ROOMS[role]?counted(n,...ROOMS[role])
      :metric==='room_count_per_unit'&&role==='bedroom'?'في كل شقة '+flatBeds(n):metric==='room_count_per_unit'&&role==='bathroom'?'في كل شقة '+flatBaths(n)
      :metric==='unit_count_per_level'?flats(n)+' في كل دور':metric==='unit_count'?flats(n)+' في المبنى كله'
      :metric==='dock_count'?counted(n,'رصيف تحميل واحد','رصيفا تحميل','أرصفة تحميل','رصيف تحميل')
      :metric==='ensuite_bedroom_count'?suites('n:'+n)
      :metric==='min_space_area_by_role_m2'?name+' '+n+' م² على الأقل'
      :label+': '+n;
    box(label,said,n,()=>line(say),said===n,hidden,row.read);
  }

  // the rooms' boxes
  if(home){
    const said=readVilla(text),beds=num(home.bedrooms),baths=num(home.bathrooms),follows=key=>away||!!home.read?.includes(key),out=hidden||away;
    if(home.villa){
      if(beds>0)total('bedroom',beds,out,follows('bedrooms'));
      if(baths>0)total('bathroom',baths,out,follows('bathrooms'));
      // «نعم» is the box as it opens: it says nothing. More than the words ask for meets them.
      const typed=suites(home.master),count=m=>m==='all'?beds??said.bedrooms??Infinity:Number((m||'').slice(2)||NaN);
      const own=home.master==='no'?(said.master&&said.master!=='no'?suites(said.master):masterBathWords(text)):said.master==='no'||count(home.master)<count(said.master)?suites(said.master):null;
      if(typed)box('الحمام الخاص',quoted(own),quoted(typed),()=>line(typed),said.master===home.master,out,follows('master'));
      for(const [key,label,room] of [['maid','غرفة خادمة','maid_room'],['driver','غرفة سائق','driver_room']])
        if(home[key]==='yes')box(label,quoted(ruledOutWords(text,room)),quoted(label),()=>line(label),said[key]==='yes',out,follows(key));
    }else{
      const units=num(home.units),scope=home.unitsScope==='per_level'?'per_level':'total',words=readResidential(text);
      if(units>0){
        const scoped=s=>s==='per_level'?' في كل دور':' في المبنى كله',{held,said:other}=flatsAgainst(text,units,scope,{under:!!plot&&parking==='pilotis'});
        box('عدد الشقق',other&&other.pre+flats(other.n,'شقتين')+other.post+scoped(other.where),flats(units,'شقتين')+scoped(scope),()=>line(flats(units)+scoped(scope)),held,out,follows('units'));
      }
      const of=kind=>flatRooms(text).find(c=>c.role===kind)?.expected??(kind==='bedroom'?words.bedrooms:null)??null,parts=[];
      const perFlat=(label,kind,n,words,key)=>rooms(label,kind,of(kind),n,()=>of(kind)===n?line('في كل شقة '+words):parts.push(words),out,follows(key));
      if(beds>0)perFlat('غرف النوم في الشقة','bedroom',beds,flatBeds(beds),'bedrooms');
      if(baths>0)perFlat('دورات المياه في الشقة','bathroom',baths,flatBaths(baths),'bathrooms');
      if(parts.length)line('في كل شقة '+parts.join(' و'));
      if(home.purpose==='rental')line('الاستخدام: شقق للتأجير');
      if(home.purpose==='family')line('الاستخدام: سكن عائلي');
    }
    const guests=readGuests(text);
    if(GUESTS[home.guests])box('مجلس الضيوف',GUESTS_SAID[guests],GUESTS[home.guests],()=>line(guests==='none'&&home.guests==='none'?GUESTS_SAID.none:GUESTS[home.guests]),guests===home.guests,out,follows('guests'));
    const city=String(home.city||'').trim().replace(/[.،,\s]+$/,''),named=readCity(text);
    // «جدة، حي الشاطئ» in the box says more than «في جدة», not otherwise; and «في الأحساء الهفوف» names both.
    const near=(a,b)=>place(a).includes(place(b))||place(b).includes(place(a)),also=(' '+place(text).replace(/[.،,؛:]/g,' ')+' ').includes(' '+place(city)+' ');
    if(city)box('المدينة',named&&!near(city,named)&&!also?named:'',city,()=>line('المدينة: '+city),named&&place(named)===place(city),out,follows('city'));
  }

  // the land's boxes, as the server compared them with the words
  if(plot){
    const out=hidden||away,gone=new Set(),kept=id=>!gone.has(id);
    for(const c of land)if(!against(c.label,c.said,c.typed,out))gone.add(c.box);
    const of=briefStreets(text),streets=(plot.streets||[]).filter(s=>SIDES.includes(s));
    const width=s=>plot.street_widths_m?.[s]??(s===streets[0]?plot.street_width_m:null)??null;
    if(kept('streets')){
      const said=streets.map(s=>[s,kept('width_'+s)?width(s):null]).filter(([s,w])=>!of.sides.includes(s)||w!=null&&of.widths[s]!==w)
        .map(([s,w])=>'شارع من '+SIDE_AR[s]+(w!=null?' بعرض '+w+' م':''));
      if(said.length)line(said.join(' و'));
    }
    if(kept('front')&&kept('streets')&&streets.length>1&&SIDES.includes(front))(entranceSides(text).some(r=>r.role==='main'&&r.expected===front)?s=>same.push(s+'.'):line)('المدخل من '+SIDE_AR[front]);
    const setbacks=SIDES.filter(s=>plot.setbacks_m?.[s]!=null&&kept('setback_'+s)).map(s=>plot.setbacks_m[s]+' م من '+SIDE_AR[s]);
    if(setbacks.length)line('ارتداد '+setbacks.join(' و'));
    if(plot.max_coverage!=null&&kept('coverage'))line('نسبة البناء لا تزيد على '+Math.round(plot.max_coverage*1e4)/100+'% من مساحة الأرض');
    if(Number.isInteger(plot.parking?.count)&&kept('parking'))line(parked(plot.parking.count));
    if(PLACE[parking]){
      const said=readParkingPlace(text);
      box('مكان المواقف',PLACE_SAID[said],PLACE[parking],()=>line('المواقف '+PLACE[parking]),said===parking,out,away);
    }
    if(plot.landing_entries){const says='مدخل كل شقة من بسطة الدرج مباشرة';if(dwelling)line(says);else unused.push(says+'.');}
  }
  // the rooms of another kind of building («8 شقق» typed, then «مستودع» or «فيلا»)
  for(const other of homes){
    const off=typedLines(text,{home:other,away:true});
    unused.push(...off.lines);left.push(...off.left.filter(l=>!left.includes(l)));
  }
  // A sentence his words hold as it stands is not said again («غرفة سائق» stands in «بدون غرفة سائق»: one
  // asked about is always said).
  const flat=' '+text.replace(/\s+/g,' ')+' ';
  const stands=l=>[' ',' و'].some(join=>{const part=join+l.slice(0,-1),at=flat.indexOf(part);return at>=0&&!/[0-9]/.test(flat[at+part.length]);});
  const sent=[...new Set(lines)].filter(l=>asked.has(l)||!stands(l));
  return {lines:sent,same:[...new Set([...same,...lines])].filter(l=>!sent.includes(l)),clashes,left,unused:[...new Set(unused)]};
}
