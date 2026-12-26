'use strict';
// The 3D on the page is one picture of one design (audit 2026-12-25), on an office over a
// basement car park:
//   1. the section cuts everything the picture holds, not only the model's own materials;
//   2. a basement storey is seen from above, with nothing of the plot over it;
//   3. a view keeps the building clear of the toolbar, on a computer and a phone held sideways;
//   4. the roof he hid and the cut he made leave with the building they were made on;
//   5. a part painted under a cut is cut too, and a press on a basement room reads and colours
//      the basement, not the first floor's room of the same id;
//   6. what he drew himself, his measure and his notes, is never cut;
//   8. a door written in one room only is open in the wall of the room beside it too.
const path=require('node:path');
const {ROOT,guestContext,openGuest}=require('./lib_guest_browser.cjs');
const {launch}=require(path.join(ROOT,'tools/pw_chromium.js'));
const ORIGIN='https://acs-viewer-layers.test';
const PLAN=require('./fixtures/viewer/office_basement.json');
const DESKTOP={name:'desktop',viewport:{width:1280,height:800}},PHONE={name:'phone',viewport:{width:393,height:852},isMobile:true,hasTouch:true},
  SIDEWAYS={name:'phone held sideways',viewport:{width:852,height:393},isMobile:true,hasTouch:true};
const failures=[];
const check=(name,value,detail='')=>{if(!value)failures.push(name+' '+detail);console.log((value?'PASS ':'FAIL ')+name+(value?'':' '+detail));};

const furnished=page=>page.waitForFunction(()=>{const s=window.ACS.stagingState?.();return s&&s.ready&&!s.pending;},null,{timeout:90000});
async function show(page,building){await page.evaluate(b=>window.ACS.setModel(b),building);await furnished(page);}
// the picture at rest: two frames in a row leave the camera where it was
const rest=page=>page.evaluate(async()=>{
  const {camera}=await import('/app/ui/workspace-ui-wiring.js');
  const at=()=>[...camera.position.toArray(),...camera.quaternion.toArray()].map(v=>v.toFixed(3)).join(),end=performance.now()+60000;
  for(let was='',still=0;still<2&&performance.now()<end;){
    const drawn=window.ACS.guestRenderStats().draws;window.ACS.requestGuestRender();
    while(window.ACS.guestRenderStats().draws===drawn&&performance.now()<end)await new Promise(done=>setTimeout(done,16));
    still=at()===was?still+1:0;was=at();
  }
});
const slide=(page,axis,value)=>page.evaluate(([axis,value])=>{const s=document.getElementById('clip_'+axis);s.value=value;s.dispatchEvent(new Event('input',{bubbles:true}));},[axis,String(value)]);
/* What the picture draws past the cut: every mesh that stands wholly or partly beyond it and is
   not cut by a plane there, by the layer of the scene it belongs to. */
const pastTheCut=(page,axis)=>page.evaluate(async axis=>{
  const {model}=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three');
  let scene=model;while(scene.parent)scene=scene.parent;
  const at=parseFloat(document.getElementById('clipVal_'+axis).textContent),out={};let beyond=0;
  scene.updateMatrixWorld(true);
  scene.traverseVisible(o=>{
    if(!o.isMesh||!o.geometry||o.name==='GROUND_PLANE')return;
    if([].concat(o.material).some(m=>m.isShaderMaterial))return;   // the sky
    const box=new T.Box3().setFromObject(o);if(!(box.max[axis]>at+.05))return;
    beyond++;const point=box.getCenter(new T.Vector3());point[axis]=box.max[axis];
    if([].concat(o.material).every(m=>(m.clippingPlanes||[]).some(p=>p.distanceToPoint(point)<0)))return;
    let top=o;while(top.parent&&top.parent!==scene)top=top.parent;out[top.name||top.type]=(out[top.name||top.type]||0)+1;
  });
  return {at,beyond,out};
},axis);
/* What is seen first along a grid of rays over the rooms of a storey, from the camera. */
const seenOn=(page,floor,template)=>page.evaluate(async([floor,template])=>{
  const {model,camera,lastBuilding}=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three');
  let scene=model;while(scene.parent)scene=scene.parent;
  scene.updateMatrixWorld(true);camera.updateMatrixWorld(true);
  const meshes=[],level=lastBuilding.levels.find(l=>'F'+l.index===floor),ray=new T.Raycaster(),count={};let n=0,own=0;
  scene.traverseVisible(o=>{if(o.isMesh&&![].concat(o.material).some(m=>m.isShaderMaterial))meshes.push(o);});
  for(const room of lastBuilding.floors[template].rooms)for(const fx of [.3,.5,.7])for(const fz of [.3,.5,.7]){
    const [x,z,w,d]=room.rect,to=new T.Vector3(x+w*fx,level.elevation+.02,z+d*fz),way=to.clone().sub(camera.position).normalize();
    ray.set(camera.position,way);const hit=ray.intersectObjects(meshes,false)[0];if(!hit)continue;n++;
    const o=hit.object,on=o.userData.floor||o.parent?.userData?.floor||'';
    // a wall of the same storey may stand in the line of sight; something of the plot may not
    if(on===floor)own++;else{let top=o;while(top.parent&&top.parent!==scene)top=top.parent;const k=(top.name||top.type)+' '+on+' '+(o.name||'').slice(0,40);count[k]=(count[k]||0)+1;}
  }
  return {n,own,count};
},[floor,template]);

/* Where the drawn building begins and ends on the screen, and the bars over the picture. */
const standing=page=>page.evaluate(async()=>{
  const {model,camera}=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three'),v=new T.Vector3();let top=Infinity,bottom=-Infinity;
  camera.updateMatrixWorld(true);
  model.traverseVisible(o=>{if(!o.isMesh||o.userData.acs_approved?.site)return;const b=new T.Box3().setFromObject(o);
    for(const x of [b.min.x,b.max.x])for(const y of [b.min.y,b.max.y])for(const z of [b.min.z,b.max.z]){v.set(x,y,z).project(camera);const at=(1-v.y)/2*innerHeight;top=Math.min(top,at);bottom=Math.max(bottom,at);}});
  const bar=document.getElementById('camBar'),line=document.getElementById('guestTour'),box=bar.getBoundingClientRect();
  return {top,bottom,bar:box.bottom,barHeight:box.height,line:line&&!line.hidden?line.getBoundingClientRect().top:innerHeight,
    tools:[...bar.querySelectorAll('button')].every(b=>{b.scrollIntoView({block:'nearest',inline:'nearest'});const r=b.getBoundingClientRect(),m=bar.getBoundingClientRect();return r.left>=m.left-1&&r.right<=m.right+1;})};
});

async function run(browser,size,body){
  const {context}=await guestContext(browser,size,ORIGIN),{page,errors}=await openGuest(context,ORIGIN);
  try{await show(page,PLAN);await body(page);check(size.name+': no page error',errors.length===0,errors.join(' | '));}
  finally{await context.close();}
}
(async()=>{
  const browser=await launch();
  try{
    await run(browser,DESKTOP,async page=>{
      // 8 · every way through of the plan is open in the picture, whichever of its two rooms lists it
      const ways=await page.evaluate(async()=>{
        const {model,lastBuilding}=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three'),walls=[],out={ways:0,oneSided:0,walls:0,shut:[]};
        model.updateMatrixWorld(true);model.traverse(o=>{if(o.isMesh&&/^WALL\|/.test(o.userData.tag||''))walls.push([o.userData.tag,new T.Box3().setFromObject(o).expandByScalar(-.01)]);});
        out.walls=walls.length;
        const line={N:([x,z])=>[true,z,x],S:([x,z,,d])=>[true,z+d,x],W:([x,z])=>[false,x,z],E:([x,z,w])=>[false,x+w,z]};
        const at=(room,door)=>{const [along,fixed,start]=line[door.edge](room.rect),u=start+door.offset;return along?[u,fixed]:[fixed,u];};
        for(const level of lastBuilding.levels){const rooms=lastBuilding.floors[level.template].rooms;
          const all=rooms.flatMap(r=>(r.doors||[]).map(d=>[r,d,at(r,d)]));
          for(const [room,door,[x,z]] of all){
            out.ways++;if(door.to!=='outside'&&!all.some(([r,,q])=>r!==room&&Math.hypot(q[0]-x,q[1]-z)<.3))out.oneSided++;
            const point=new T.Vector3(x,(level.elevation||0)+1,z),wall=walls.find(([,box])=>box.containsPoint(point));
            if(wall)out.shut.push(door.id+' · '+wall[0]);}}
        return out;});
      check('no wall stands in a doorway of the plan',ways.walls>20&&ways.oneSided>=5&&ways.shut.length===0,JSON.stringify(ways));
      // 2 · the basement, by its own button and from above
      await page.evaluate(()=>window.ACS.guestView('top','F-1'));await rest(page);
      const under=await seenOn(page,'F-1','base');
      check('the basement is what its own view shows',under.n>10&&under.own===under.n,JSON.stringify(under));
      await page.evaluate(()=>window.ACS.guestView('top','F0'));await rest(page);
      const ground=await seenOn(page,'F0','ground');
      check('the ground floor is seen as before',ground.n>10&&ground.own/ground.n>.95,JSON.stringify(ground));
      const plot=await page.evaluate(async()=>{const {model}=await import('/app/ui/workspace-ui-wiring.js');let s=model;while(s.parent)s=s.parent;let g=null;s.traverse(o=>{if(o.name==='GROUND_PLANE')g=o;});return g.position.y;});
      check('the ground is back at its own height',Math.abs(plot+.1)<1e-6,String(plot));
      // 3 · the storey drawn below the toolbar
      const clear=await standing(page);
      check('no part of the building lies under the toolbar',clear.bar>0&&clear.top>=clear.bar-1,JSON.stringify(clear));
      // 1 · the cut, on every layer
      await page.evaluate(()=>window.ACS.guestView('exterior'));
      await page.locator('#cbClip').click();
      for(const axis of ['x','y']){
        await slide(page,axis,axis==='x'?50:45);await rest(page);
        const past=await pastTheCut(page,axis);
        check('nothing stands past the cut ('+axis+')',past.beyond>20&&Object.keys(past.out).length===0,JSON.stringify(past));
        if(axis==='x')await slide(page,axis,100);
      }
      // the height slider runs over the building itself, from its lowest floor to its roof
      const heights=await page.evaluate(async()=>{
        const {model}=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three'),s=document.getElementById('clip_y'),kept=s.value,out=[];
        for(const v of [0,10,50,99]){s.value=v;s.dispatchEvent(new Event('input',{bubbles:true}));out.push(parseFloat(document.getElementById('clipVal_y').textContent));}
        s.value=kept;s.dispatchEvent(new Event('input',{bubbles:true}));let roof=-Infinity;
        model.traverse(o=>{if(o.isMesh&&/^(ROOF|WALL)\|/.test(o.userData.tag||''))roof=Math.max(roof,new T.Box3().setFromObject(o).max.y);});
        return {out,roof};});
      check('the height slider runs from the lowest floor to the roof',Math.abs(heights.out[0]+3.5)<.11&&heights.out[1]>heights.out[0]&&heights.out[3]<=heights.roof&&heights.out[3]>heights.roof-.4,JSON.stringify(heights));
      // 5 · painted under the cut, and in the basement
      const painted=await page.evaluate(async()=>{
        const W=await import('/app/ui/workspace-ui-wiring.js'),room=(template,id)=>W.lastBuilding.floors[template].rooms.find(r=>r.id===id);
        const cutOn=o=>[].concat(o.material).every(m=>(m.clippingPlanes||[]).length===3),walls=[];
        const names={base:W.roomOfTag('FLOOR|F-1|b_park|plate').room.name,first:W.roomOfTag('FLOOR|F1|b_park|plate').room.name};
        W.applyFinish('WALL|F-1|b_park|wN0','wall','#aa8866');
        W.model.traverse(o=>{if(o.isMesh&&(o.userData.tag||'').startsWith('WALL|F-1|b_park|'))walls.push(cutOn(o));});
        const before=new Set();W.model.traverse(o=>before.add(o));
        W.applyFinish('FLOOR|F-1|b_park|w','ceiling','#223344');
        const T=await import('three'),laid=[];W.model.updateMatrixWorld(true);
        W.model.traverse(o=>{if(o.isMesh&&!before.has(o))laid.push(new T.Box3().setFromObject(o).max.y);});
        return {names,walls,laid,base:room('base','b_park'),first:room('first','b_park')};});
      check('a wall painted under the cut is cut',painted.walls.length>0&&painted.walls.every(Boolean),JSON.stringify(painted.walls));
      check('the basement room is read as itself',painted.names.base==='مواقف القبو'&&painted.names.first==='قاعة اجتماعات',JSON.stringify(painted.names));
      check('the colour goes to the basement room alone',painted.base.wall_color==='#aa8866'&&painted.base.ceiling_color==='#223344'&&!painted.first.wall_color&&!painted.first.ceiling_color,JSON.stringify([painted.base,painted.first]));
      check('a surface laid for a colour lies in the basement',painted.laid.every(y=>y<=0),JSON.stringify(painted.laid));
      // 6 · what he drew himself stays whole: the dots of his measure and his notes, past the cut too
      const drawn=await page.evaluate(async()=>{
        const W=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three'),box=new T.Box3().setFromObject(W.model),far=box.max.clone();
        W.setTool('measure');W.addMeasurePoint(box.min.clone());W.addMeasurePoint(far.clone());W.shownDesign.setNotes([{text:'ملاحظة',p:far.toArray()}]);W.updateVis();
        const seen=[];for(const group of [W.measure.marks,W.shownDesign.markers])group.traverse(o=>{if(o.material)seen.push(!(o.material.clippingPlanes||[]).length);});
        W.setTool('none');W.shownDesign.setNotes([]);return seen;});
      check('his measure and his notes are not cut',drawn.length>=5&&drawn.every(Boolean),JSON.stringify(drawn));
      // 4 · another building opens whole, with its roof
      const opened=()=>page.evaluate(async()=>{
        const {model}=await import('/app/ui/workspace-ui-wiring.js');let scene=model,cut=0,roof=0,shown=0;while(scene.parent)scene=scene.parent;
        scene.traverseVisible(o=>{if(o.isMesh&&[].concat(o.material).some(m=>(m.clippingPlanes||[]).some(p=>p.constant<1e5)))cut++;});
        const keys=new Set(window.ACS.exportModel().levels.filter(l=>l.kind==='roof').map(l=>'F'+l.index));
        model.traverse(o=>{if(o.isMesh&&keys.has(o.userData.floor)){roof++;if(o.visible)shown++;}});
        return {cut,roof,shown,slider:document.getElementById('clip_y').value,label:document.getElementById('clipVal_y').textContent};});
      const sample=async kind=>{await page.evaluate(k=>window.ACS.guestWorkspace.sample(k),kind);await furnished(page);await page.evaluate(()=>window.ACS.guestView('exterior'));};
      await sample('villa');
      const next=await opened();
      check('the next building opens whole',next.cut===0&&next.slider==='100'&&next.label==='—',JSON.stringify(next));
      // 7 · his notes stand on the building they were written on, and come back with it
      const notes=()=>page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js');
        return {said:window.ACS.engineerNotes().map(n=>n.text),dots:W.shownDesign.markers.children.filter(o=>/^NOTE\|/.test(o.name)).length,
          count:document.getElementById('noteCount').textContent,mode:document.getElementById('bNoteMode').classList.contains('active')};});
      await page.evaluate(async()=>{const W=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three');let floor;
        W.model.traverse(o=>{if(!floor&&(o.userData.tag||'').startsWith('FLOOR|F0|'))floor=o;});
        document.getElementById('bNoteMode').click();W.shownDesign.openNote(floor,new T.Vector3(1,0,1));
        document.getElementById('nmText').value='وسّع هذه الغرفة';document.getElementById('nmSave').click();window.__noted=window.ACS.exportModel();});
      const noted=await notes();
      check('his note is written',JSON.stringify(noted)===JSON.stringify({said:['وسّع هذه الغرفة'],dots:1,count:'1',mode:true}),JSON.stringify(noted));
      await page.locator('#floors button',{hasText:'إخفاء السطح'}).click();
      const without=await opened();
      check('the roof he hides is hidden',next.roof>0&&next.shown>0&&without.shown===0,JSON.stringify([next,without]));
      await sample('residential');
      const other=await opened();
      check('another building has its roof',other.roof>0&&other.shown>0,JSON.stringify(other));
      const elsewhere=await notes();
      check('his notes are not on another building',JSON.stringify(elsewhere)===JSON.stringify({said:[],dots:0,count:'0',mode:false}),JSON.stringify(elsewhere));
      const line=()=>page.evaluate(()=>document.getElementById('notesList').textContent);
      const left=await line();
      check('and he is told how many stayed behind',left==='ملاحظاتك التي لم تُنفَّذ (1) بقيت مع التصميم السابق، وتعود حين تفتحه.',left);
      await page.evaluate(()=>window.ACS.setModel(structuredClone(window.__noted)));
      const again=await notes();
      check('nothing is said where none stayed',!(await line()).includes('بقيت مع'),await line());
      check('and are back with their own',again.said.join()==='وسّع هذه الغرفة'&&again.dots===1&&again.count==='1',JSON.stringify(again));
      await page.evaluate(()=>window.ACS.setModel(structuredClone(window.__noted),{edit:true}));
      check('a change to the same building keeps them',(await notes()).dots===1,'');
      // 5 · the same where the plan gives no heights, and where two storeys share one plan
      const colour=(plan,tag,surface,template)=>page.evaluate(async([plan,tag,surface,template])=>{
        const W=await import('/app/ui/workspace-ui-wiring.js'),T=await import('three');window.ACS.setModel(plan);
        const before=new Set(),laid=[];W.model.traverse(o=>before.add(o));W.applyFinish(tag,surface,'#334455');W.model.updateMatrixWorld(true);
        W.model.traverse(o=>{if(o.isMesh&&!before.has(o))laid.push(new T.Box3().setFromObject(o).max.y);});
        const of=name=>W.lastBuilding.floors[name].rooms.find(r=>r.id==='b_park')[surface+'_color'];
        return {laid,shared:of(template),own:of(W.lastBuilding.levels.at(-1).template)};
      },[plan,tag,surface,template]);
      const flat=structuredClone(PLAN);for(const level of flat.levels)delete level.elevation;
      const low=await colour(flat,'FLOOR|F-1|b_park|w','ceiling','base');
      check('without heights the surface is still laid in the basement',low.shared==='#334455'&&low.laid.length===1&&low.laid[0]<0,JSON.stringify(low));
      const twice=structuredClone(PLAN),top=twice.levels.filter(l=>l.kind!=='roof').at(-1);
      twice.levels=[...twice.levels.filter(l=>l.kind!=='roof'),{...top,id:'L2',index:top.index+1,elevation:top.elevation+3.7}];
      const alone=await colour(twice,'WALL|F'+(top.index+1)+'|b_park|wN0','wall',top.template);
      check('one storey of a shared plan is coloured alone',alone.shared===undefined&&alone.own==='#334455',JSON.stringify(alone));
    });
    await run(browser,PHONE,async page=>{
      await page.evaluate(()=>window.ACS.guestView('top','F-1'));await rest(page);
      const under=await seenOn(page,'F-1','base');
      check('phone: the basement is what its own view shows',under.n>10&&under.own===under.n,JSON.stringify(under));
    });
    await run(browser,SIDEWAYS,async page=>{
      for(const [floor,template] of [['F0','ground'],['F-1','base']]){
        await page.evaluate(f=>window.ACS.guestView('top',f),floor);await rest(page);
        const at=await standing(page),seen=await seenOn(page,floor,template);
        check('sideways: the whole storey stands between the toolbar and the line of rooms ('+floor+')',at.bar>0&&at.top>=at.bar-1&&at.bottom<=at.line+1&&at.bottom-at.top>90,JSON.stringify(at));
        check('sideways: every tool can be reached, in one row',at.tools&&at.barHeight<70,JSON.stringify(at));
        check('sideways: the storey is what its own view shows',seen.n>10&&seen.own/seen.n>.95,JSON.stringify(seen));
      }
    });
  }finally{await browser.close();}
  if(failures.length){console.error('FAILED '+failures.length+'\n'+failures.join('\n'));process.exit(1);}
  console.log('PASS the 3D is one picture of one design');
})().catch(error=>{console.error(error);process.exit(1);});
