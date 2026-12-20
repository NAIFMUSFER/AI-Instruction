// «أدوات المجسّم» under the signed-in 3D viewers (owner 2026-12-10, from his phone: «بدل ما يكون
// عرض المجسّم والمجسّم بالأدوات ليه التكرار»). One press on «عرض المجسّم ثلاثي الأبعاد» shows the
// model and these tools with it, where step ٤ used to open the visitor's studio page
// («/?studio=1») with a second copy of the same model.
//
// The tools, in a row of tabs with one section open (a phone shows them under the model):
//   الطبقات  the model's parts by kind, with their counts, each shown or hidden;
//   الألوان  a colour for the walls, the floors, the roof and ceilings or the doors, as the
//            visitor's studio offered («الألوان والتشطيبات»), shown only, never saved;
//   المقطع   a cut along the width, the height or the depth, in metres;
//   القياس   the distance between two tapped points, or the area inside tapped points;
//   الشمس    the sun for a day and an hour at a city, on the plan's north; the place and the
//            north are said as assumptions unless the project states them;
//   ملاحظات  notes for the engineer, carried as text to «تعديل بالكتابة» (step ٣), unsent;
//   وصف      the storeys and their rooms in words, with their sizes;
//   تنزيل    the version's model data file, as every other file is downloaded.
// Everything here is view only: no version changes, nothing calls the AI or any paid service,
// nothing is saved. The viewer hands an adapter (approved-viewer.mjs) and inserts .element.
import { COLOR_SWATCH, swatchClass } from './finish-palette.mjs';
import * as THREE from 'three';
import {solarPosition,sunDirection} from '../render/realism.mjs';

const OFF=31;   // a hidden part's layer: not drawn, casts no shadow, not hit by a tap
export const LAYER_LABELS={WALL:'الجدران',FLOOR:'الأرضيات',ROOF:'السطح والأسقف',DOOR:'الأبواب',WINDOW:'النوافذ',STAIR:'الدرج',
  FURN:'الأثاث',OBJ:'عناصر الغرف',LIGHT:'الإنارة',ELEC:'الكهرباء',HVAC:'التكييف',CAMERA:'الكاميرات',SAFETY:'السلامة',
  MEP:'الخدمات',SITE:'الموقع',OTHER:'أجزاء أخرى'};
const ORDER=Object.keys(LAYER_LABELS);
const layerKey=kind=>Object.hasOwn(LAYER_LABELS,kind)?kind:'OTHER';

// The designer's parts by the names they carry (the part, then its parents): a layer for
// each; «أجزاء أخرى» for a name that says nothing known («L0»).
const DESIGNER_LAYERS=[['SITE',/^site[_\s-]|garden|lawn|pool|landscape|street|fence|gate|palm|tree|موقع|حديقة|مسبح|سور/],
  ['WINDOW',/window|glaz|glass|نافذ|شباك|زجاج/],['DOOR',/(?<!out)door|باب/],['STAIR',/stair|step|rail|درج|سلم/],
  ['ROOF',/roof|parapet|سطح|دروة/],['WALL',/wall|facade|جدار|واجهة/],['FLOOR',/floor|slab|ceiling|أرضي|بلاطة/],
  ['FURN',/furn|sofa|bed|table|chair|desk|cabinet|kitchen|wardrobe|أثاث/],['LIGHT',/light|lamp|إنارة/],['MEP',/mep|hvac|duct|pipe|elec|تكييف/]];
export function designerLayer(object){
  for(let o=object;o;o=o.parent){
    const name=String(o.name||'').toLowerCase();if(!name)continue;
    for(const [key,test] of DESIGNER_LAYERS)if(test.test(name))return key;
  }
  return 'OTHER';
}

const number=new Intl.NumberFormat('ar-SA-u-nu-latn',{maximumFractionDigits:2});
const metres=value=>number.format(Math.round(value*100)/100)+' م';
const MONTHS=['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];
const MONTH_DAYS=[31,28,31,30,31,30,31,31,30,31,30,31];
export function dayOfYear(date=new Date()){
  const day=Math.round((Date.UTC(date.getFullYear(),date.getMonth(),date.getDate())-Date.UTC(date.getFullYear(),0,1))/864e5)+1;
  return Math.min(365,Math.max(1,day));
}
export function dayName(day){
  let left=Math.min(365,Math.max(1,Math.round(day)));
  for(let i=0;i<12;i++){if(left<=MONTH_DAYS[i])return left+' '+MONTHS[i];left-=MONTH_DAYS[i];}
  return '31 ديسمبر';
}
export function clockName(hour){const t=Math.round(hour*60);return Math.floor(t/60)+':'+String(t%60).padStart(2,'0');}
// Cities and their latitudes (degrees north), with the words a project may name them by.
export const CITIES=[['الرياض',24.71],['جدة',21.49,'جده'],['مكة المكرمة',21.39,'مكة','مكه'],['المدينة المنورة',24.47,'المدينة'],
  ['الدمام',26.42],['الخبر',26.22],['الظهران',26.29],['الأحساء',25.38,'الهفوف','الاحساء'],['الجبيل',27.01],['الطائف',21.27],
  ['أبها',18.22,'ابها'],['خميس مشيط',18.31],['جازان',16.89,'جيزان'],['نجران',17.49],['الباحة',20.01],['حائل',27.52],
  ['تبوك',28.38],['القصيم (بريدة)',26.33,'القصيم','بريدة','عنيزة'],['ينبع',24.09],['عرعر',30.98],['سكاكا',29.97,'الجوف']];
export function cityIndex(text){
  const said=String(text||'').trim();if(said.length<2)return -1;
  return CITIES.findIndex(([name,,...words])=>[name,...words].some(word=>said.includes(word)||(said.length>2&&word.includes(said))));
}
const SIDES=['الشمال','الشمال الشرقي','الشرق','الجنوب الشرقي','الجنوب','الجنوب الغربي','الغرب','الشمال الغربي'];
export const sideOf=azimuth=>SIDES[Math.round((((azimuth*180/Math.PI)%360)+360)%360/45)%8];
// The plan's north in the scene: the plan's top is -z, turned clockwise by `deg` (north-marker.mjs).
export function northVector(deg=0){const t=deg*Math.PI/180;return new THREE.Vector3(Math.sin(t),0,-Math.cos(t));}
// The area inside points on the plan (x, z), whatever their height.
export function planArea(points){
  let sum=0;for(let i=0;i<points.length;i++){const a=points[i],b=points[(i+1)%points.length];sum+=a.x*b.z-b.x*a.z;}
  return Math.abs(sum)/2;
}
const NOTE_HEAD='نفّذ ملاحظات المهندس التالية على التصميم، مع الحفاظ على المتطلبات المؤكدة والأقفال وعدم حذف الغرف:\n';
const kept=new Map();   // the notes of a version while this page is open (a.key)
let serial=0;

// a: {host, scene, camera, canvas, parts, kindOf(mesh), bounds, clipPlanes (the materials' shared
// array), pick(raycaster)→hit, changed(), light, northDeg, sun(direction|null, sky),
// linked(hidden), selection()→{what,floor,room}, storeys()→[{title,rooms}], key, city,
// notes(text), download()}.
export function attachModelTools(a){
  const doc=a.canvas.ownerDocument,id='mt'+(++serial);
  const make=(tag,text,parent,className)=>{const node=doc.createElement(tag);if(text!=null)node.textContent=text;if(className)node.className=className;parent?.append(node);return node;};
  const button=(text,parent,action,pressed)=>{const b=make('button',text,parent);b.type='button';if(pressed!==undefined)b.setAttribute('aria-pressed',String(pressed));b.addEventListener('click',action);return b;};
  const panel=make('section',null,null,'mt-panel');panel.setAttribute('aria-labelledby',id+'-title');
  const head=make('div',null,panel,'mt-head');make('h3','أدوات المجسّم',head).id=id+'-title';
  make('p','للعرض فقط: لا تتغيّر نسختك، ولا يُستدعى الذكاء الاصطناعي، ولا يُحفظ شيء.',head,'mt-note');
  const tabs=make('div',null,panel,'mt-tabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','أدوات المجسّم');
  const sections=new Map();let open=null;
  function section(key,label){
    const tab=make('button',label,tabs),body=make('div',null,panel,'mt-section');
    tab.type='button';tab.id=id+'-'+key+'-tab';tab.setAttribute('role','tab');tab.setAttribute('aria-controls',id+'-'+key);tab.tabIndex=-1;
    body.id=id+'-'+key;body.setAttribute('role','tabpanel');body.setAttribute('aria-labelledby',tab.id);body.hidden=true;body.dataset.tool=key;
    tab.addEventListener('click',()=>show(key));sections.set(key,{tab,body});return body;
  }
  function show(key){
    if(!sections.has(key))return;
    if(open==='measure'&&key!=='measure')setMode(null);
    open=key;
    for(const [name,{tab,body}] of sections){const on=name===key;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1;body.hidden=!on;}
    if(key==='sun'&&!study)applyStudy(true);
    if(key==='notes')where();
  }
  tabs.addEventListener('keydown',event=>{
    const keys=[...sections.keys()],at=keys.indexOf(open);
    const next={ArrowLeft:at+1,ArrowRight:at-1,Home:0,End:keys.length-1}[event.key];
    if(next===undefined)return;event.preventDefault();
    const key=keys[(next+keys.length)%keys.length];show(key);sections.get(key).tab.focus();
  });
  const changed=()=>a.changed?.();

  // الطبقات: every part of the model in one layer by its kind; the count is its parts.
  const layers=section('layers','الطبقات'),counts=new Map(),hidden=new Set(),boxes=new Map();
  for(const mesh of a.parts){const key=layerKey(a.kindOf(mesh));counts.set(key,(counts.get(key)||0)+1);}
  const order=[...counts.keys()].sort((x,y)=>ORDER.indexOf(x)-ORDER.indexOf(y));
  const grid=make('div',null,layers,'mt-grid');
  for(const key of order){
    const row=make('label',null,grid,'mt-check'),box=make('input',null,row);box.type='checkbox';box.checked=true;box.dataset.layer=key;
    make('span',LAYER_LABELS[key],row);make('b',number.format(counts.get(key)),row).dataset.count=key;
    box.addEventListener('change',()=>setLayer(key,box.checked));boxes.set(key,box);
  }
  function setLayer(key,shown){
    if(shown)hidden.delete(key);else hidden.add(key);
    for(const mesh of a.parts)if(layerKey(a.kindOf(mesh))===key)mesh.layers.set(shown?0:OFF);
    boxes.get(key).checked=shown;a.linked?.(hidden);changed();
  }
  button('أظهر كل الطبقات',make('div',null,layers,'mt-row'),()=>{for(const key of [...hidden])setLayer(key,true);});
  make('p','الرقم بجانب كل طبقة عدد أجزائها في المجسّم. الإخفاء للعرض فقط.',layers,'mt-muted');

  // الألوان: the colour of a kind of surface, on copies of its parts' materials (a colour
  // multiplies a finish's picture); «الألوان الأصلية» puts the model's own back. The copies keep
  // the materials' shared clipping planes, so a section still cuts them.
  const colours=section('colours','الألوان'),SURFACES=[['WALL','الجدران'],['FLOOR','الأرضيات'],['ROOF','السطح والأسقف'],['DOOR','الأبواب']].filter(([key])=>counts.has(key));
  const own=new Map(),painted=new Map();   // mesh → [its material, the copy shown]; kind → colour name
  const tinted=(material,hex)=>{const copy=material.clone();copy.clippingPlanes=material.clippingPlanes;copy.color?.setHex(hex);return copy;};
  function paint(key,hex){
    for(const mesh of a.parts){
      if(layerKey(a.kindOf(mesh))!==key)continue;
      const was=own.get(mesh);
      if(was&&mesh.material!==was[1]){own.delete(mesh);continue;}   // the viewer gave it another material meanwhile
      if(hex===null){if(was){mesh.material=was[0];[].concat(was[1]).forEach(m=>m.dispose());own.delete(mesh);}continue;}
      if(was){[].concat(was[1]).forEach(m=>m.color?.setHex(hex));continue;}
      const copy=Array.isArray(mesh.material)?mesh.material.map(m=>tinted(m,hex)):tinted(mesh.material,hex);
      own.set(mesh,[mesh.material,copy]);mesh.material=copy;
    }
  }
  let surface=SURFACES[0]?.[0]||null,swatches=[],colourOut=null,custom=null;
  if(!surface)make('p','لا توجد في هذا المجسّم جدران أو أرضيات معروفة النوع لتلوينها.',colours,'mt-muted');
  else{
    const field=make('label','السطح',colours,'mt-field'),pick=make('select',null,field);
    for(const [key,label] of SURFACES){const option=make('option',label,pick);option.value=key;}
    pick.addEventListener('change',()=>{surface=pick.value;markColours();});
    function choose(hex){
      paint(surface,Number.parseInt(hex.slice(1),16));
      painted.set(surface,COLOR_SWATCH.find(([,value])=>value===hex)?.[0]||hex);
      markColours();changed();
    }
    const row=make('div',null,colours,'mt-swatches');row.setAttribute('role','group');row.setAttribute('aria-label','الألوان المتاحة');
    const more=make('details',null,colours),summary=make('summary','كل الألوان ('+COLOR_SWATCH.length+')',more);
    summary.style.minHeight='44px';
    const extra=make('div',null,more,'mt-swatches');
    swatches=COLOR_SWATCH.map(([name,hex],i)=>{
      const b=button('',i<10?row:extra,()=>choose(hex),false);
      b.setAttribute('aria-label',name);b.title=name;b.dataset.colour=name;make('i',null,b,swatchClass(i)).setAttribute('aria-hidden','true');
      return b;
    });
    const customLabel=make('label','لون مخصص',colours,'mt-field');
    custom=make('input',null,customLabel);custom.type='color';custom.style.minHeight='44px';
    custom.addEventListener('change',()=>choose(custom.value));
    colourOut=make('p','',colours,'mt-out');colourOut.setAttribute('aria-live','polite');
    button('الألوان الأصلية',make('div',null,colours,'mt-row'),()=>{for(const [key] of SURFACES)paint(key,null);painted.clear();markColours();changed();});
    make('p','الألوان للعرض فقط ولا تدخل في ملفات التصميم. لتغيير لون في التصميم اكتبه في «ملاحظات».',colours,'mt-muted');
    markColours();
  }
  function markColours(){
    const selected=painted.get(surface);
    for(const b of swatches)b.setAttribute('aria-pressed',String(selected===b.dataset.colour));
    if(custom){
      const material=a.parts.find(part=>layerKey(a.kindOf(part))===surface)?.material;
      const initial=[].concat(material)[0]?.color?.getHexString?.()||'ffffff';
      custom.value=COLOR_SWATCH.find(([name])=>name===selected)?.[1]||selected||'#'+initial;
    }
    if(colourOut)colourOut.textContent=painted.size?SURFACES.filter(([key])=>painted.has(key)).map(([key,label])=>label+': '+painted.get(key)).join(' · '):'ألوان المجسّم الأصلية.';
  }

  // المقطع: one cut a direction, in metres from the building's edge. The planes join the
  // materials' own clipping planes the first time a cut is asked for.
  const cut=section('section','المقطع'),box=a.bounds.clone(),size=box.getSize(new THREE.Vector3()),far=Math.max(size.x,size.y,size.z,1)*1e3;
  const planes=[new THREE.Plane(new THREE.Vector3(-1,0,0),far),new THREE.Plane(new THREE.Vector3(0,-1,0),far),new THREE.Plane(new THREE.Vector3(0,0,-1),far)];
  const axes=[['x','قصّ بالعرض'],['y','قصّ بالارتفاع'],['z','قصّ بالعمق']],ranges=[],readouts=[];let joined=false;
  axes.forEach(([axis,label],i)=>{
    const row=make('label',null,cut,'mt-range');make('span',label,row);const said=make('output','بلا قصّ',row);
    const range=make('input',null,row);range.type='range';range.min=String(box.min[axis]);range.max=String(box.max[axis]);range.step='0.05';range.value=range.max;range.dataset.axis=axis;
    range.addEventListener('input',()=>{
      if(!joined){a.clipPlanes.push(...planes);joined=true;}
      const value=Number(range.value),whole=box.max[axis]-value<.051;
      planes[i].constant=whole?far:value;said.textContent=whole?'بلا قصّ':'يبقى '+metres(value-box.min[axis])+' من '+metres(size[axis]);changed();
    });
    ranges.push(range);readouts.push(said);
  });
  button('بلا مقطع',make('div',null,cut,'mt-row'),()=>{ranges.forEach((range,i)=>{range.value=range.max;planes[i].constant=far;readouts[i].textContent='بلا قصّ';});changed();});
  make('p','العرض والعمق على اتجاهي المخطط، والأرقام بالمتر من طرف المبنى. القصّ للعرض فقط.',cut,'mt-muted');

  // القياس: taps on the model (a.pick) while a measure is chosen; a tap on a room opens no card then.
  const measure=section('measure','القياس'),modes=make('div',null,measure,'mt-row');
  const distanceButton=button('قياس مسافة',modes,()=>setMode(mode==='distance'?null:'distance'),false);
  const areaButton=button('قياس مساحة',modes,()=>setMode(mode==='area'?null:'area'),false);
  button('مسح القياس',modes,()=>{points=[];draw();report();changed();});
  const measured=make('p','اختر نوع القياس ثم اضغط على المجسّم.',measure,'mt-out');measured.setAttribute('aria-live','polite');
  make('p','القياس على المجسّم المعروض بين نقاط تضغطها، للمراجعة فقط؛ المرجع أبعاد المخطط.',measure,'mt-muted');
  let mode=null,points=[],distance=null,area=null;
  const marks=new THREE.Group();marks.name='ACS_MEASURE';marks.userData.presentationOnly=true;a.scene.add(marks);
  const extent=Math.max(size.x,size.y,size.z,1),dot=new THREE.SphereGeometry(Math.min(.25,Math.max(.06,extent/220)),14,10);
  const ink=new THREE.MeshBasicMaterial({color:0xd9480f,depthTest:false,transparent:true}),lineInk=new THREE.LineBasicMaterial({color:0xd9480f,depthTest:false,transparent:true});
  function setMode(next){
    mode=next;distanceButton.setAttribute('aria-pressed',String(mode==='distance'));areaButton.setAttribute('aria-pressed',String(mode==='area'));
    if(next){points=[];draw();changed();}
    measured.textContent=mode==='distance'?'اضغط نقطتين على المجسّم لقياس المسافة بينهما.':mode==='area'?'اضغط نقاط حدود المساحة على المجسّم بالترتيب، ثلاثًا على الأقل.':distance!==null||area!==null?measured.textContent:'اختر نوع القياس ثم اضغط على المجسّم.';
  }
  function draw(){
    for(const child of [...marks.children]){marks.remove(child);if(child.isLine)child.geometry.dispose();}
    for(const point of points){const mesh=new THREE.Mesh(dot,ink);mesh.position.copy(point);mesh.renderOrder=20;marks.add(mesh);}
    if(points.length>1){
      const path=mode==='area'&&points.length>2?[...points,points[0]]:points;
      const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints(path),lineInk);line.renderOrder=20;marks.add(line);
    }
  }
  function report(){
    distance=null;area=null;
    if(!points.length){measured.textContent=mode?'اضغط على المجسّم.':'اختر نوع القياس ثم اضغط على المجسّم.';return;}
    if(mode==='area'||points.length>2){
      if(points.length<3){measured.textContent='حدّدت '+number.format(points.length)+' من ثلاث نقاط على الأقل.';return;}
      area=planArea(points);let edge=0;points.forEach((p,i)=>{const q=points[(i+1)%points.length];edge+=Math.hypot(p.x-q.x,p.z-q.z);});
      measured.textContent='المساحة: '+number.format(Math.round(area*100)/100)+' م² على المسقط الأفقي · المحيط '+metres(edge);return;
    }
    if(points.length<2){measured.textContent='حُدّدت النقطة الأولى. اضغط النقطة الثانية.';return;}
    const [p,q]=points;distance=p.distanceTo(q);
    measured.textContent='المسافة: '+metres(distance)+' (أفقيًا '+metres(Math.hypot(p.x-q.x,p.z-q.z))+'، رأسيًا '+metres(Math.abs(p.y-q.y))+')';
  }
  const caster=new THREE.Raycaster(),pointer=new THREE.Vector2();
  function tap(event){
    if(!mode)return false;
    const rect=a.canvas.getBoundingClientRect();
    pointer.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);caster.setFromCamera(pointer,a.camera);
    const hit=a.pick(caster);
    if(!hit){measured.textContent='لم يُصب الضغط المجسّم. اضغط على جدار أو أرضية.';return true;}
    if(mode==='distance'&&points.length>1)points=[];
    points.push(hit.point.clone());draw();report();changed();return true;
  }

  // الشمس: the sun of a day and a solar hour at a city's latitude, turned to the plan's north.
  const sunBody=section('sun','الشمس'),found=cityIndex(a.city);
  let study=null,day=dayOfYear(),hour=15,city=found>=0?found:0,chosen=false;
  const dayRow=make('label',null,sunBody,'mt-range');make('span','اليوم',dayRow);const dayOut=make('output','',dayRow);
  const dayRange=make('input',null,dayRow);dayRange.type='range';dayRange.min='1';dayRange.max='365';dayRange.step='1';dayRange.value=String(day);dayRange.dataset.sun='day';
  const hourRow=make('label',null,sunBody,'mt-range');make('span','الساعة (بالتوقيت الشمسي)',hourRow);const hourOut=make('output','',hourRow);
  const hourRange=make('input',null,hourRow);hourRange.type='range';hourRange.min='5';hourRange.max='19';hourRange.step='0.25';hourRange.value=String(hour);hourRange.dataset.sun='hour';
  const cityRow=make('label','المدينة',sunBody,'mt-field'),citySelect=make('select',null,cityRow);
  CITIES.forEach(([name],i)=>{const option=make('option',name,citySelect);option.value=String(i);});citySelect.value=String(city);
  const sunOut=make('p','',sunBody,'mt-out');sunOut.setAttribute('aria-live','polite');
  const assumed=make('div',null,sunBody,'mt-muted');assumed.setAttribute('role','note');
  const placeNote=make('p','',assumed),northDeg=Number(a.northDeg)||0;
  make('p',northDeg?'الشمال كما ذُكر للمخطط، مستدار '+number.format(northDeg)+'° عن أعلاه، كسهم «ش» في اللوحات.':'افتراض: الشمال هو أعلى المخطط، كسهم «ش» في اللوحات، ما لم يُذكر غير ذلك.',assumed);
  make('p','الساعة بالتوقيت الشمسي (الظهر عند أعلى الشمس). الحساب تقريبي للعرض، وليس دراسة ظلال معتمدة.',assumed);
  button('إرجاع شمس العرض',make('div',null,sunBody,'mt-row'),()=>{study=null;a.sun?.(null,true);sunText();});
  let position=null;
  function sunText(){
    dayOut.textContent=dayName(day);hourOut.textContent=clockName(hour);
    const name=CITIES[city][0],said=String(a.city||'').trim();
    placeNote.textContent=chosen?'المكان: '+name+' كما اخترته.':found>=0?'المكان: '+name+' من بيانات مشروعك.'
      :said?'افتراض: مدينة مشروعك «'+said+'» ليست في القائمة، فالحساب على خط عرض الرياض. اختر أقرب مدينة.':'افتراض: المكان الرياض لأن المشروع لا يذكر مدينة. اختر مدينتك من القائمة.';
    if(!study){sunOut.textContent='شمس العرض المعتادة. حرّك اليوم أو الساعة لرؤية الظل في وقته.';return;}
    const up=position.elevation*180/Math.PI;
    sunOut.textContent=clockName(hour)+' · '+dayName(day)+' · '+name+' · '+(up>0?'ارتفاع الشمس '+number.format(Math.round(up))+'° · تأتي من '+sideOf(position.azimuth):'الشمس تحت الأفق في هذا الوقت، فلا ظل؛ يبقى المجسّم مضاءً للعرض.');
  }
  function applyStudy(sky){
    position=solarPosition({latitude:CITIES[city][1],day,hour});
    study=sunDirection(position,northVector(northDeg));a.sun?.(study,sky);sunText();
  }
  for(const [range,set] of [[dayRange,v=>{day=v;}],[hourRange,v=>{hour=v;}]]){
    range.addEventListener('input',()=>{set(Number(range.value));applyStudy(false);});
    range.addEventListener('change',()=>{set(Number(range.value));applyStudy(true);});
  }
  citySelect.addEventListener('change',()=>{city=Number(citySelect.value)||0;chosen=true;applyStudy(true);});
  sunText();

  // ملاحظات: notes for the engineer, each on the room or part chosen in the model when written.
  let notes=null,noteList=null,carry=null,whereNow=null;
  const list=kept.get(a.key)||[];
  if(a.notes){
    notes=section('notes','ملاحظات');
    const field=make('textarea',null,notes);field.rows=3;field.maxLength=500;field.setAttribute('aria-label','ملاحظة للمهندس');field.placeholder='مثال: كبّر نافذة المجلس';
    whereNow=make('p','',notes,'mt-muted');
    const row=make('div',null,notes,'mt-row');
    button('أضف الملاحظة',row,()=>{
      const text=field.value.replace(/\s+/g,' ').trim();if(!text){field.focus();return;}
      const at=a.selection?.()||null,place=[at?.what,at?.floor,at?.room].filter(Boolean).join(' · ')||'عام';
      list.push({place,text});kept.set(a.key,list);field.value='';drawNotes();
    });
    carry=button('انقلها إلى «تعديل بالكتابة»',row,()=>{
      if(!list.length)return;
      const text=(NOTE_HEAD+list.map((note,i)=>(i+1)+'. '+note.place+': '+note.text).join('\n')).slice(0,4000);
      list.length=0;kept.delete(a.key);drawNotes();a.notes(text);
    });
    noteList=make('ol',null,notes,'mt-list');
    make('p','لا يُرسل شيء من هنا. تُكتب ملاحظاتك في «تعديل بالكتابة» في الخطوة ٣، وهناك ترى التكلفة وتؤكّد قبل الإرسال.',notes,'mt-muted');
    drawNotes();
  }
  function where(){
    if(!whereNow)return;const at=a.selection?.()||null;
    whereNow.textContent=at?'تُربط الملاحظة بالمختار في المجسّم: '+[at.what,at.floor,at.room].filter(Boolean).join(' · ')+'.':'اضغط غرفة أو عنصرًا في المجسّم لربط الملاحظة به، أو اكتبها عامة.';
  }
  function drawNotes(){
    noteList.replaceChildren();carry.disabled=!list.length;
    list.forEach((note,i)=>{const item=make('li',note.place+': '+note.text,noteList);const drop=button('حذف',item,()=>{list.splice(i,1);drawNotes();});drop.setAttribute('aria-label','حذف الملاحظة '+(i+1));});
  }

  // وصف: the storeys and their rooms in words, for a reader that cannot see the model.
  const description=section('text','وصف'),storeys=a.storeys?.()||[];
  const rooms=storeys.reduce((n,storey)=>n+storey.rooms.length,0);
  make('p',storeys.length?'عدد الأدوار: '+number.format(storeys.length)+' · عدد الفراغات: '+number.format(rooms):'لا توجد أسماء غرف في بيانات هذا المجسّم.',description,'mt-out');
  for(const storey of storeys){
    make('h4',storey.title,description);const items=make('ul',null,description,'mt-list');
    for(const room of storey.rooms)make('li',room.name+': '+room.size+(String(room.basis).startsWith('صافية')?' صافيًا':'')+' · '+room.area,items);
    if(!storey.rooms.length)make('li','بلا غرف مسمّاة.',items);
  }
  const describedBy=a.canvas.getAttribute('aria-describedby');a.canvas.setAttribute('aria-describedby',description.id);

  // تنزيل: the version's model data, checked against its receipt as every file is (the workspace).
  const files=section('download','تنزيل');
  if(a.download){
    button('نزّل ملف بيانات المجسّم',make('div',null,files,'mt-row'),()=>a.download());
    make('p','ملف نصي بأبعاد هذه النسخة وأدوارها وغرفها وفتحاتها، يقرؤه المهندس أو برنامج آخر. تنزيله لا يغيّر شيئًا في مشروعك.',files,'mt-muted');
  }else make('p','ملف بيانات المجسّم يُنزَّل بعد اعتماد هذه النسخة.',files,'mt-muted');
  make('p','للصورة: «لقطة عالية الجودة» في أزرار العرض أعلاه.',files,'mt-muted');

  show('layers');
  const seen=object=>{for(let o=object;o;o=o.parent)if(o.visible===false)return false;return true;};
  const lightWay=()=>a.light?a.light.position.clone().sub(a.light.target.position).normalize().toArray():null;
  const inspect=()=>({tab:open,size:size.toArray(),
    layers:order.map(key=>({key,label:LAYER_LABELS[key],count:counts.get(key),shown:!hidden.has(key),
      drawn:a.parts.filter(mesh=>layerKey(a.kindOf(mesh))===key&&mesh.layers.test(a.camera.layers)&&seen(mesh)).length})),
    colours:{surfaces:SURFACES.map(([key])=>key),surface,painted:Object.fromEntries(painted),
      tinted:SURFACES.map(([key])=>[key,a.parts.filter(mesh=>layerKey(a.kindOf(mesh))===key&&own.get(mesh)?.[1]===mesh.material).length]),
      sample:Object.fromEntries(SURFACES.map(([key])=>{const mesh=a.parts.find(m=>layerKey(a.kindOf(m))===key);const m=[].concat(mesh?.material)[0];return [key,m?.color?m.color.getHex():null];})),
      sharedPlanes:[...own.values()].every(([,copy])=>[].concat(copy).every(m=>m.clippingPlanes===a.clipPlanes))},
    section:{joined,planes:a.clipPlanes.length,cuts:planes.map(plane=>plane.constant<far?plane.constant:null)},
    measure:{mode,points:points.map(point=>point.toArray()),distance,area},
    sun:{study:Boolean(study),day,hour,city:CITIES[city][0],latitude:CITIES[city][1],assumedPlace:!chosen&&found<0,direction:study?study.toArray():null,light:lightWay(),
      elevation:position?position.elevation*180/Math.PI:null},
    notes:list.map(note=>({...note})),storeys:storeys.map(storey=>({title:storey.title,rooms:storey.rooms.map(room=>room.name)})),download:Boolean(a.download)});
  // Read-only state for tests and support, on the viewer's host as its own (acsViewer); it changes nothing.
  const container=a.host||null;
  if(container)container.acsModelTools={inspect};
  return {
    element:panel,tap,inspect,
    // The presentation sun took over («الشمس» in «خيارات العرض»): the study is off.
    endStudy(){if(study){study=null;sunText();}},
    dispose(){
      for(const [key] of SURFACES)paint(key,null);
      for(const child of [...marks.children])if(child.isLine)child.geometry.dispose();
      a.scene.remove(marks);dot.dispose();ink.dispose();lineInk.dispose();panel.remove();
      if(describedBy)a.canvas.setAttribute('aria-describedby',describedBy);else a.canvas.removeAttribute('aria-describedby');
      if(container?.acsModelTools?.inspect===inspect)delete container.acsModelTools;
    }};
}
