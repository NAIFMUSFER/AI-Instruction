'use strict';
// Launch audit, in Chromium: the approved model furnished, and where a tap-walk ends. On the
// approved «إطلاق2-فيلا» (walk_start_fixture.py: the designer's villa approved through the
// canonical workspace and compiled by the shipped approved 3D handoff; its «model» file the
// version's own model, as the page hands it to the viewer, options.loadBuilding):
//   A. The model opens first; only then is its model asked for, and its rooms are furnished
//      (approvedStaging): a group per storey beside the approved meshes, never among them.
//      «أثاث (للعرض)» hides and shows it, with its note; the floor chosen shows its own storey's
//      pieces; a tap chooses the file's part behind a piece, never the piece; a piece stops the
//      walker (and with the furniture hidden the walker walks on). No model, or a fault, or the
//      version gone meanwhile: no furniture, and the model as it was.
//   B. Audit FM-20 / FV-8: walked up to a wall (the eye 60 cm from it), a tap on the floor at its
//      foot ends there, turned smoothly to the most open way, a metre or more open ahead; a tap
//      on open floor ends on its own heading.
// The rules themselves are in test_approved_staging.mjs.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-approved-staging-'));
execFileSync(process.env.PYTHON||'python',['tests/remediation/walk_start_fixture.py',output],{cwd:ROOT,stdio:'inherit'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'walk-start-fixture.json'),'utf8'));
const approvedBytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
assert.ok(fixture.model&&Array.isArray(fixture.model.levels)&&fixture.model.floors,'the fixture carries the version\'s own model');
// The room of the version's model a point stands in (plan x, z; its storey by height): {id, rect, level}.
const roomAt=(x,y,z)=>{
  const level=fixture.model.levels.filter(l=>l.kind!=='roof').map((l,i)=>({l,index:Number.isInteger(l.index)?l.index:i})).sort((a,b)=>a.index-b.index).filter(({index})=>y>=index*(fixture.model.floor_height||3.2)-.5).pop();
  const room=(fixture.model.floors[level?.l.template]?.rooms||[]).find(r=>x>=r.rect[0]&&x<=r.rect[0]+r.rect[2]&&z>=r.rect[1]&&z<=r.rect[1]+r.rect[3]);
  return room?{id:room.id,rect:room.rect,level:level.index}:null;
};
const HOST='approved-staging.test';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
const NOTE='الأثاث المعروض للتوضيح فقط: ليس من النسخة المعتمدة ولا يدخل في ملفاتها ولا في التصدير.';
const results=[],evidence={};
const check=(ok,label,detail)=>{if(!ok)throw new assert.AssertionError({message:label+(detail===undefined?'':': '+JSON.stringify(detail))});results.push({ok:true,label});console.log('PASS '+label);};
const section=async(name,body,after)=>{try{await body();}catch(error){results.push({ok:false,label:name});console.log('FAIL '+name+': '+String(error.message||error).split('\n')[0].slice(0,600));}
  finally{if(after)await after().catch(()=>{});}};
const flat=(a,b)=>Math.hypot(b[0]-a[0],b[2]-a[2]);
const turnOf=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
const deg=a=>(a*180/Math.PI).toFixed(1)+'°';

async function open(browser){
  const context=await browser.newContext({viewport:{width:1280,height:860}});
  const page=await context.newPage(),errors=[],warnings=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('console',message=>{if(/ACS staging skipped/.test(message.text()))warnings.push(message.text());});
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!==HOST)return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!file.startsWith(PUB+path.sep)&&!file.startsWith(path.join(ROOT,'node_modules')+path.sep))return route.fulfill({status:404,body:''});
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    const type=file.endsWith('.css')?'text/css':file.endsWith('.json')?'application/json':file.endsWith('.glb')?'model/gltf-binary':file.endsWith('.png')?'image/png':file.endsWith('.jpg')?'image/jpeg':'text/javascript';
    return route.fulfill({contentType:type,body:fs.readFileSync(file)});
  });
  await page.goto('https://'+HOST+'/');
  return {context,page,errors,warnings};
}
// Mount the approved viewer; `mode` says what its loadBuilding does: 'model' (after 400 ms),
// 'fail' (rejects), 'none' (null), 'gone' (the version changes while it is asked for).
function mount(page,mode){
  return page.evaluate(async({bytes,revision,receipt,model,mode})=>{
    const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
    const host=document.getElementById('cwViewer');window.dispose?.();
    window.loads=[];window.opened=false;window.live=true;
    const loadBuilding=()=>{
      window.loads.push({opened:window.opened,settled:host.acsViewer?.settledFrames||0,meshes:host.acsViewer?.meshCount||0});
      if(mode==='fail')return Promise.reject(new Error('the model file did not come'));
      if(mode==='none')return Promise.resolve(null);
      if(mode==='gone'){window.live=false;return Promise.resolve(model);}
      return new Promise(resolve=>setTimeout(()=>resolve(model),400));
    };
    window.dispose=await showApprovedGLTF(host,new Uint8Array(bytes),revision,{receipt,quality:'low',isCurrent:()=>window.live,loadBuilding,onFailure:message=>{window.failure=message;}});
    window.opened=true;
  },{bytes:approvedBytes,revision:fixture.revision,receipt:fixture.receipt,model:fixture.model,mode});
}
// The first thing an eye meets along a flat heading (forward is (-sin, -cos)) within `far`, in 2 cm steps.
function firstAhead(page,eye,yaw,far){
  return page.evaluate(({eye,yaw,far})=>{
    const view=document.getElementById('cwViewer').acsViewer;
    for(let k=1;k*.02<=far+1e-9;k++){const t=k*.02,hit=view.sight(eye,[eye[0]-Math.sin(yaw)*t,eye[1],eye[2]-Math.cos(yaw)*t]);if(hit&&hit!=='ceiling')return {t:+t.toFixed(2),hit};}
    return null;
  },{eye,yaw,far});
}
// Where a world point is on the page, from the view's camera as the walker places it (pitch, yaw).
function onScreen(page,point){
  return page.evaluate(async point=>{
    const THREE=await import('three'),host=document.getElementById('cwViewer'),s=host.acsViewer.inspect(),canvas=host.querySelector('canvas'),rect=canvas.getBoundingClientRect();
    const camera=new THREE.PerspectiveCamera(s.fov,s.aspect,.05,500);camera.position.fromArray(s.camera);
    if(s.walk.active)camera.rotation.set(s.walk.pitch,s.walk.yaw,0,'YXZ');else camera.lookAt(new THREE.Vector3().fromArray(s.target));
    camera.updateMatrixWorld();const p=new THREE.Vector3().fromArray(point).project(camera);
    return {x:rect.left+(p.x+1)/2*rect.width,y:rect.top+(1-p.y)/2*rect.height,inside:Math.abs(p.x)<.95&&Math.abs(p.y)<.95&&p.z<1};
  },point);
}
async function forward(page,ms){await page.mouse.move(5,5);await page.keyboard.down('KeyW');await page.waitForTimeout(ms);await page.keyboard.up('KeyW');}

async function main(browser){
  const {context,page,errors,warnings}=await open(browser);page.setDefaultTimeout(20000);
  try{
    const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect());
    const settle=()=>page.waitForFunction(()=>!document.getElementById('cwViewer').acsViewer.activeAnimation,null,{timeout:60000});
    const rest=()=>page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
    const walk=async()=>{const s=await inspect();return {...s.walk,camera:s.camera};};
    const options=async()=>{if(!await page.locator('.av-more').evaluate(d=>d.open))await page.locator('.av-more summary').click();};
    const furniture=async()=>{await options();await page.getByRole('button',{name:'أثاث (للعرض)',exact:true}).click();await page.waitForTimeout(150);};
    // Turn the walker by a horizontal drag (the walker turns 0.0055 rad a pixel), then look down by a vertical one.
    const box=async()=>page.locator('#cwViewer canvas').boundingBox();
    const turnTo=async heading=>{
      const s=await walk(),delta=Math.atan2(Math.sin(heading-s.yaw),Math.cos(heading-s.yaw)),b=await box(),x=b.x+b.width/2,y=b.y+b.height/2;
      await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x-delta/.0055,y,{steps:Math.max(8,Math.ceil(Math.abs(delta)/.0055/12))});await page.mouse.up();await rest();
      return walk();
    };
    const lookDown=async pitch=>{
      const s=await walk(),b=await box(),x=b.x+b.width/2,y=b.y+b.height*.3,dy=(s.pitch-pitch)/.0045;
      await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x,y+dy,{steps:16});await page.mouse.up();await rest();
      return walk();
    };
    const endWalk=async()=>{if((await inspect()).walk.active){await page.keyboard.press('Escape');await settle();await page.waitForTimeout(300);}};
    const record=evidence;
    await mount(page,'model');
    let before=null;
    await section('A: the model opens first, then its rooms are furnished',async()=>{
      before=await inspect();
      check(before.settledFrames>=1&&!before.staging,'the approved model is drawn before any furniture ('+before.settledFrames+' frames)',{settled:before.settledFrames,staging:before.staging});
      await page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.inspect().staging,null,{timeout:90000});
      const loads=await page.evaluate(()=>window.loads),s=await inspect();record.loads=loads;record.staging={...s.staging,boxes:s.staging.boxes.length};
      check(loads.length===1&&loads[0].opened===true&&loads[0].settled>=1,'its model is asked for once, after the viewer opened and drew',loads);
      check(s.staging.items>20&&s.staging.colliders>10&&s.staging.meshes>0,'the rooms are furnished: '+s.staging.items+' items, '+s.staging.colliders+' pieces a walker meets, '+s.staging.meshes+' meshes',record.staging);
      check(JSON.stringify(s.staging.storeys.map(r=>r.floor).sort())==='["F0","F1"]'&&s.staging.storeys.every(r=>r.shown),'a group for each storey, both shown',s.staging.storeys);
      check(s.staging.on&&s.staging.shown&&s.staging.button&&s.staging.pressed,'«أثاث (للعرض)» is offered, pressed',{on:s.staging.on,button:s.staging.button});
      check(s.staging.note===NOTE&&await page.locator('.av-furniture-note').isVisible(),'with its note under the view: «'+NOTE+'»',s.staging.note);
      check(s.meshCount===before.meshCount&&s.triangleCount===before.triangleCount&&s.visibleMeshCount===before.visibleMeshCount,'the approved meshes are as they were: none added, counted or hidden',{before:[before.meshCount,before.visibleMeshCount],after:[s.meshCount,s.visibleMeshCount]});
      const built=s.framedBounds;
      check(built&&s.staging.boxes.every(b=>b.box[0]>=built.min[0]-.01&&b.box[2]>=built.min[2]-.01&&b.box[3]<=built.max[0]+.01&&b.box[5]<=built.max[2]+.01),'every piece stands on the model',built);
      check(s.staging.boxes.some(b=>b.floor==='F1'&&b.kind==='bed')&&s.staging.boxes.some(b=>b.floor==='F0'&&/sofa|majlis|seat/.test(b.kind)),'beds upstairs, seats downstairs',[...new Set(s.staging.boxes.map(b=>b.floor+':'+b.kind))]);
      await page.waitForFunction(()=>document.getElementById('cwViewer').acsViewer.inspect().staging.pieces>0,null,{timeout:60000});
      const real=await inspect();record.realPieces=real.staging.pieces;
      check(real.staging.pieces>0&&real.staging.colliders===s.staging.colliders,'then the real pieces take the drawn ones\' place ('+real.staging.pieces+' pieces, the same '+real.staging.colliders+' colliders)',{pieces:real.staging.pieces});
    });
    await section('A: «أثاث (للعرض)» hides and shows it, and the floor chosen shows its own storey',async()=>{
      await furniture();let s=await inspect();
      check(!s.staging.on&&!s.staging.shown&&!s.staging.pressed&&s.staging.note===null&&!await page.locator('.av-furniture-note').isVisible(),'pressed, the furniture and its note are gone',{on:s.staging.on,shown:s.staging.shown});
      await furniture();s=await inspect();
      check(s.staging.on&&s.staging.shown&&s.staging.pressed&&s.staging.note===NOTE,'pressed again, they are back');
      await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption('0');await settle();s=await inspect();
      check(s.staging.storeys.find(r=>r.floor==='F0').shown&&!s.staging.storeys.find(r=>r.floor==='F1').shown,'the ground floor chosen: its pieces, not the upper floor\'s',s.staging.storeys);
      await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption('all');await settle();s=await inspect();
      check(s.staging.storeys.every(r=>r.shown),'all floors: all their pieces',s.staging.storeys);
    });
    await section('A: a tap chooses the file\'s part behind a piece, never the piece',async()=>{
      await page.locator('[data-view="interior"]').click();await settle();await page.waitForTimeout(300);
      const s=await inspect(),room=roomAt(...s.camera),rect=room.rect;record.interiorRoom=room;
      // A piece of the room the view looks into, seen first along the eye's line to it.
      let pick=null;
      for(const b of s.staging.boxes.filter(b=>b.floor==='F'+room.level&&b.box[0]>=rect[0]-.01&&b.box[3]<=rect[0]+rect[2]+.01&&b.box[2]>=rect[1]-.01&&b.box[5]<=rect[1]+rect[3]+.01)){
        const top=[(b.box[0]+b.box[3])/2,b.box[4]-.02,(b.box[2]+b.box[5])/2],seen=await page.evaluate(({from,to})=>document.getElementById('cwViewer').acsViewer.sight(from,to),{from:s.camera,to:top});
        const at=await onScreen(page,top);if(seen&&seen.startsWith('PQ_APPROVED_STAGING')&&at.inside){pick={b,top,at,seen};break;}
      }
      record.tap=pick&&{kind:pick.b.kind,seen:pick.seen,at:[Math.round(pick.at.x),Math.round(pick.at.y)]};
      check(pick,'from «داخل الفراغ» ('+room.id+') a piece of the room is what the eye meets at a point on the screen',record.tap);
      await page.mouse.click(pick.at.x,pick.at.y);await page.waitForTimeout(400);
      const chosen=await page.evaluate(()=>[...document.querySelectorAll('#cwViewer .av-inspector .av-info-ids bdi')].map(n=>n.textContent));
      const card=(await inspect()).roomCard;record.tap.chosen=chosen;record.tap.card=card;
      check((card||chosen.some(t=>/^[A-Z]+\|F-?\d+\|/.test(t)))&&!chosen.some(t=>/STAGING/.test(t)),'the tap chose the file\'s own part behind it ('+(card?card.name:chosen.find(t=>/^[A-Z]+\|/.test(t)))+'), not the piece',record.tap);
      await page.keyboard.press('Escape');await page.waitForTimeout(200);
    });
    await section('A: a piece stops the walker; with the furniture hidden it walks on',async()=>{
      await page.locator('[data-view="interior"]').click();await settle();await page.waitForTimeout(300);
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();
      const start=await walk(),s=await inspect(),F=start.feet,feetY=start.floor,r=.28,storey='F'+roomAt(F[0],feetY+.1,F[2]).level;
      check(s.presentation.walkStaged>0,'the walk counts the pieces shown ('+s.presentation.walkStaged+')');
      // A piece between knee and eye, straight along a wall's line (so the body meets it square),
      // with nothing else of the furniture in the way.
      const body=s.staging.boxes.filter(b=>b.floor===storey&&b.box[4]>feetY+.3&&b.box[1]<feetY+1.75);
      const along=(b,h)=>{const dx=-Math.round(Math.sin(h)),dz=-Math.round(Math.cos(h));
        if(dx){if(F[2]+r<=b.box[2]||F[2]-r>=b.box[5])return null;const d=dx>0?b.box[0]-F[0]:F[0]-b.box[3];return d-r;}
        if(F[0]+r<=b.box[0]||F[0]-r>=b.box[3])return null;const d=dz>0?b.box[2]-F[2]:F[2]-b.box[5];return d-r;};
      let pick=null;
      for(const h of [0,Math.PI/2,Math.PI,-Math.PI/2])for(const b of body){
        const gap=along(b,h);if(gap===null||gap<.4||gap>3||b.box[4]>feetY+1.55)continue;
        if(body.some(o=>o!==b&&(g=>g!==null&&g>-r&&g<gap+.05)(along(o,h))))continue;
        const wall=await firstAhead(page,[F[0],feetY+.5,F[2]],h,gap+r);if(wall&&!/^PQ_APPROVED_STAGING/.test(wall.hit))continue;
        if(!pick||gap<pick.gap)pick={h,b,gap};
      }
      record.piece=pick&&{kind:pick.b.kind,box:pick.b.box,heading:deg(pick.h),gap:pick.gap,feet:F};
      check(pick,'a '+(pick&&pick.b.kind)+' stands '+(pick&&pick.gap.toFixed(2))+' m ahead along a wall\'s line, nothing else of the furniture before it',record.piece);
      const turned=await turnTo(pick.h);
      check(turnOf(turned.yaw,pick.h)<.03,'the walker turned to it ('+deg(turned.yaw)+')',{yaw:turned.yaw,want:pick.h});
      await forward(page,Math.min(6000,1200+pick.gap/1.6*1000*1.6));await rest();
      const stopped=await walk(),gap=along(pick.b,pick.h)===null?null:(()=>{const h=pick.h,dx=-Math.round(Math.sin(h)),dz=-Math.round(Math.cos(h)),f=stopped.feet;
        return (dx?(dx>0?pick.b.box[0]-f[0]:f[0]-pick.b.box[3]):(dz>0?pick.b.box[2]-f[2]:f[2]-pick.b.box[5]))-r;})();
      record.piece.stopped={feet:stopped.feet,gap};
      check(gap!==null&&gap>=-1e-3&&gap<.12&&flat(F,stopped.feet)>pick.gap-.15,'W walked it up to the '+pick.b.kind+' and it stopped the body there ('+(gap&&gap.toFixed(3))+' m short)',record.piece.stopped);
      await furniture();await forward(page,1200);await rest();
      const on=await walk();record.piece.hidden={feet:on.feet};
      check(flat(stopped.feet,on.feet)>.4,'with the furniture hidden the walker walks on through its place ('+flat(stopped.feet,on.feet).toFixed(2)+' m)',record.piece.hidden);
      await furniture();
      check((await inspect()).staging.shown,'and it is shown again');
    },endWalk);
    await section('B: a tap at a wall\'s foot ends turned away from it; a tap on open floor keeps its heading',async()=>{
      await page.locator('[data-view="interior"]').click();await settle();await page.waitForTimeout(300);
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();
      const start=await walk(),s=await inspect(),F=start.feet,feetY=start.floor,r=.28,eyeY=feetY+1.6,storey='F'+roomAt(F[0],feetY+.1,F[2]).level;
      const body=s.staging.boxes.filter(b=>b.floor===storey&&b.box[4]>feetY+.3&&b.box[1]<feetY+1.75);
      const crosses=(b,h,far)=>{const dx=-Math.round(Math.sin(h)),dz=-Math.round(Math.cos(h));
        if(dx){if(F[2]+r<=b.box[2]||F[2]-r>=b.box[5])return false;const d=dx>0?b.box[0]-F[0]:F[0]-b.box[3];return d>-r&&d<far;}
        if(F[0]+r<=b.box[0]||F[0]-r>=b.box[3])return false;const d=dz>0?b.box[2]-F[2]:F[2]-b.box[5];return d>-r&&d<far;};
      // A wall of the room square ahead, 1.2 to 5 m off, with no piece in the way of the body.
      let pick=null;
      for(const h of [0,Math.PI/2,Math.PI,-Math.PI/2]){
        const wall=await firstAhead(page,[F[0],eyeY,F[2]],h,5);if(!wall||!/^(WALL|WINDOW)\|/.test(wall.hit)||wall.t<1.2)continue;
        if(body.some(b=>crosses(b,h,wall.t)))continue;
        if(!pick||wall.t<pick.wall.t)pick={h,wall};
      }
      let hidden=false;
      if(!pick){
        // every wall of the room is behind a piece from here: the furniture hidden for this part
        await furniture();hidden=true;
        for(const h of [0,Math.PI/2,Math.PI,-Math.PI/2]){const wall=await firstAhead(page,[F[0],eyeY,F[2]],h,5);if(wall&&/^(WALL|WINDOW)\|/.test(wall.hit)&&wall.t>=1.2&&(!pick||wall.t<pick.wall.t))pick={h,wall};}
      }
      record.wall={heading:pick&&deg(pick.h),wall:pick&&pick.wall,furnitureHidden:hidden};
      check(pick,'a wall stands '+(pick&&pick.wall.t)+' m ahead along one of the room\'s lines',record.wall);
      const turned=await turnTo(pick.h);
      check(turnOf(turned.yaw,pick.h)<.03,'the walker turned to it ('+deg(turned.yaw)+')');
      let last=turned,still=0;const began=Date.now();
      while(Date.now()-began<30000&&still<2){await forward(page,500);await rest();const now=await walk();still=flat(now.feet,last.feet)<.01?still+1:0;last=now;}
      const at=await walk(),near=await firstAhead(page,at.camera,at.yaw,1.2);record.wall.stood={feet:at.feet,ahead:near};
      check(near&&near.t>=.5&&near.t<1,'W walked it up to the wall: the eye stands '+(near&&near.t)+' m from it',record.wall.stood);
      const down=await lookDown(-1.15);
      check(down.pitch<-1,'it looks down at the floor ('+deg(down.pitch)+')',{pitch:down.pitch});
      const foot=[at.feet[0]-Math.sin(at.yaw)*.42,at.floor,at.feet[2]-Math.cos(at.yaw)*.42],spot=await onScreen(page,foot);
      check(spot.inside,'the floor at the wall\'s foot is on the screen',spot);
      const seen=[];
      await page.mouse.click(spot.x,spot.y);
      for(let k=0;k<80;k++){const w=await walk();seen.push(w.face);if(!w.moving&&k>2)break;await page.waitForTimeout(50);}
      await rest();const after=await walk(),clear=await firstAhead(page,after.camera,after.yaw,1);
      record.wall.tap={ended:after.ended,yaw:after.yaw,face:after.face,turning:seen.some(f=>f!==null),clear,feet:after.feet};
      check(after.ended&&after.ended.ahead<1,'the tap-walk ended with '+(after.ended&&after.ended.ahead)+' m open ahead',record.wall.tap);
      check(Math.abs(after.ended.turned)>.01&&turnOf(after.yaw,after.ended.to)<.02&&after.face===null,'it turned '+deg(Math.abs(after.ended.turned))+' to the most open way, and rests there',record.wall.tap);
      check(seen.some(f=>f!==null),'smoothly, frame by frame (not at once)',seen.slice(0,10));
      check(!clear,'now a metre or more is open ahead of the eye',clear);
      check(flat(at.feet,after.feet)<.05,'where it stood',{from:at.feet,to:after.feet});
      // On open floor: the tap point 1.2 m ahead along the heading it now faces.
      const ahead=[after.feet[0]-Math.sin(after.yaw)*1.2,after.floor,after.feet[2]-Math.cos(after.yaw)*1.2],there=await onScreen(page,ahead);
      check(there.inside,'open floor ahead is on the screen',there);
      await page.mouse.click(there.x,there.y);await page.waitForTimeout(200);await rest();
      const open=await walk();record.wall.open={ended:open.ended,feet:open.feet,yaw:open.yaw};
      check(open.ended&&open.ended.turned===0&&open.ended.to===open.ended.from&&open.ended.ahead>=1,'a tap-walk ending with room ahead keeps its heading ('+(open.ended&&open.ended.ahead)+' m open)',record.wall.open);
      if(hidden)await furniture();
    },endWalk);
    await section('A: no model, a fault, or the version gone: no furniture, the model as it was',async()=>{
      for(const mode of ['fail','none','gone']){
        await mount(page,mode);
        await page.waitForFunction(()=>window.loads.length===1,null,{timeout:60000});await page.waitForTimeout(2500);
        const state=await page.evaluate(()=>{const v=document.getElementById('cwViewer').acsViewer;return v?{staging:v.inspect().staging,settled:v.settledFrames,button:[...document.querySelectorAll('#cwViewer .av-more button')].find(b=>b.textContent==='أثاث (للعرض)')?.hidden}:null;});
        record['mount_'+mode]=state;
        check(state&&state.staging===null&&state.button===true&&state.settled>=1,mode+': the model is shown, without furniture and without its button',state);
      }
    });
    await section('no page errors, no staging fault',async()=>check(errors.length===0&&warnings.length===0,'no page errors, no staging fault',{errors,warnings}));
  }finally{await context.close();}
}

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  await main(browser);
}catch(error){console.error(error);results.push({ok:false,label:'run'});}
finally{await browser?.close();}
  const out=process.env.ACS_APPROVED_STAGING_OUTPUT;if(out){fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,'approved-staging-evidence.json'),JSON.stringify({results,evidence},null,1));}
  const failed=results.filter(r=>!r.ok);
  console.log('APPROVED STAGING: '+(results.length-failed.length)+' passed, '+failed.length+' failed'+(failed.length?' ('+failed.map(r=>r.label).join('; ')+')':''));
  if(failed.length)process.exitCode=1;
})();
