'use strict';
// Launch round 5: where a walk begins. A tester reported the walks of «إطلاق2-فيلا» stuck at
// their start; on the live site (aaa4979) both walks of that villa walk from every start the
// page offers, by the keys and by the pad (the round-4 tester's phone script dragged the view,
// which looks around, and never touched the walk's pad). What can still hold a walk at its
// start is the eye's 60 cm (keepSight, WALK_SIGHT): a walk that begins facing a wall nearer
// than that cannot step forward until the walker turns, and nothing tells the walker so. Every
// walk now begins able to walk ahead (ui/walk-rules.mjs walkHeading): it turns, the least it
// must, to a heading with room to walk; one that has room keeps its heading. On that villa
// (fixtures/designer/villa_launch2.building and villa_launch2_model.glb, as the live page
// fetched them; walk_start_fixture.py compiles the approved model from the building):
//   A. The designer's «تجوّل بالداخل» from a camera of its model a step (30 cm) from the living
//      room's north wall and facing it, where no building.json lies over the model (the view
//      keeps the designer's camera): computer (W) and phone (the pad).
//   B. The approved model's «تجوّل» from «داخل الفراغ» turned with the mouse until a wall stands
//      within 60 cm ahead of the eye.
// In each: W (or the pad) walks the walker on, at the one pace, turned no more than a quarter
// turn and its eye clear 60 cm ahead (the designer's walked on until the eye stops 60 cm short
// of the next wall); a start with room ahead keeps its heading.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-walk-start-'));
execFileSync(process.env.PYTHON||'python',['tests/remediation/walk_start_fixture.py',output],{cwd:ROOT,stdio:'inherit'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'walk-start-fixture.json'),'utf8'));
const approvedBytes=[...fs.readFileSync(path.join(output,fixture.gltf))];
// The living room «صالة المعيشة» (level_0_living_1, 1.6..7.3 x 9.6..14.3): its north wall on
// z = 9.6, 20 cm thick, its inner face at z = 9.7; solid between its west wall and the
// garden's sliding door (x 1.7..3.25). The camera stands 30 cm from that face, looking at it.
const NEAR={name:'CAM_07_الصالة عند الجدار',label:'الصالة عند الجدار',eye:[2.4,1.6,10.0],yaw:0,face:9.7};
// The designer's model.glb with that camera added (a node in its scene, as its own are).
function withCamera(bytes,{name,eye,yaw}){
  const json=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8')),bin=bytes.subarray(20+bytes.readUInt32LE(12));
  json.cameras.push({name,type:'perspective',perspective:{aspectRatio:16/9,yfov:1.0,zfar:500,znear:.1}});
  json.nodes.push({name,camera:json.cameras.length-1,translation:eye,rotation:[0,Math.sin(yaw/2),0,Math.cos(yaw/2)]});
  json.scenes[json.scene||0].nodes.push(json.nodes.length-1);
  let text=Buffer.from(JSON.stringify(json),'utf8');text=Buffer.concat([text,Buffer.alloc((4-text.length%4)%4,0x20)]);
  const head=Buffer.alloc(20);head.write('glTF',0,'ascii');head.writeUInt32LE(2,4);head.writeUInt32LE(20+text.length+bin.length,8);head.writeUInt32LE(text.length,12);head.write('JSON',16,'ascii');
  return Buffer.concat([head,text,bin]);
}
const designerBytes=[...withCamera(fs.readFileSync(path.join(ROOT,fixture.designer_glb)),NEAR)];
const HOST='walk-start.test';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
const results=[],evidence={designer:{},approved:{}};
const check=(ok,label,detail)=>{if(!ok)throw new assert.AssertionError({message:label+(detail===undefined?'':': '+JSON.stringify(detail))});results.push({ok:true,label});console.log('PASS '+label);};
// Each part is its own section: one that fails is reported and the next still runs.
// `after` puts the view back (ends a walk a failure left running) for the next section.
const section=async(name,body,after)=>{try{await body();}catch(error){results.push({ok:false,label:name});console.log('FAIL '+name+': '+String(error.message||error).split('\n')[0].slice(0,500));}
  finally{if(after)await after().catch(()=>{});}};
const flat=(a,b)=>Math.hypot(b[0]-a[0],b[2]-a[2]);
const turnOf=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));

async function open(browser,phone){
  const context=await browser.newContext(phone?{viewport:{width:390,height:844},deviceScaleFactor:1,hasTouch:true,isMobile:true}:{viewport:{width:1280,height:860}});
  const page=await context.newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());if(url.hostname!==HOST)return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
    let file=path.resolve(PUB,'.'+url.pathname);
    if(url.pathname.startsWith('/vendor/three@0.160.0/'))file=path.join(ROOT,'node_modules','three',url.pathname.slice('/vendor/three@0.160.0/'.length));
    if(!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
    return route.fulfill({contentType:file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(file)});
  });
  await page.goto('https://'+HOST+'/');
  return {context,page,errors};
}
// The first thing an eye meets along a flat heading (forward is (-sin, -cos)), within `far`:
// {t, hit} in 2 cm steps, the view's own ray (its sight(from, to)); null when nothing is that near.
function firstAhead(page,viewer,eye,yaw,far){
  return page.evaluate(({viewer,eye,yaw,far})=>{
    const view=document.getElementById('cwViewer')[viewer];
    for(let k=1;k*.02<=far+1e-9;k++){const t=k*.02,hit=view.sight(eye,[eye[0]-Math.sin(yaw)*t,eye[1],eye[2]-Math.cos(yaw)*t]);if(hit&&hit!=='ceiling')return {t:+t.toFixed(2),hit};}
    return null;
  },{viewer,eye,yaw,far});
}
// Forward for `ms`: W on a computer, the round pad pushed up on a phone (a touch, held).
async function forward(page,phone,ms){
  if(!phone){await page.mouse.move(5,5);await page.keyboard.down('KeyW');await page.waitForTimeout(ms);await page.keyboard.up('KeyW');return;}
  const pad=await page.locator('.cw-walk-pad').boundingBox(),cdp=await page.context().newCDPSession(page);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:pad.x+pad.width/2,y:pad.y+pad.height/2-40,id:1}]});
  await page.waitForTimeout(ms);await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await cdp.detach();
}
// Forward until the walker stands still (something stops it), then its state.
async function walkToStop(page,phone,read,limit=30000){
  let last=await read(),still=0;const began=Date.now();
  while(Date.now()-began<limit&&still<3){await forward(page,phone,400);const now=await read();still=flat(now.feet,last.feet)<.01?still+1:0;last=now;}
  return last;
}

async function designer(browser,phone){
  const device=phone?'phone':'computer';
  const {context,page,errors}=await open(browser,phone);page.setDefaultTimeout(15000);
  try{
    await page.evaluate(async bytes=>{
      const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showDesignerModel(document.getElementById('cwViewer'),new Uint8Array(bytes),{quality:'low',onFailure:message=>{window.failure=message;}});
    },designerBytes);
    const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
    const ahead=(eye,yaw,far)=>firstAhead(page,'acsDesignerViewer',eye,yaw,far);
    const press=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.waitForTimeout(200);};
    const walk=async()=>{const s=await inspect();return {...s.walk,camera:s.camera,walkFrom:s.walkFrom};};
    const rest=()=>page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsDesignerViewer.inspect().walk;return w&&!w.moving;},null,{timeout:60000});
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsDesignerViewer,null,{timeout:60000});
    const endWalk=async()=>{if((await inspect()).walking)await press('إنهاء التجول');};
    const record=evidence.designer[device]={};
    await section('designer '+device+': a walk that begins facing a wall walks on',async()=>{
      await press(NEAR.label);let state=await inspect();
      check(state.plan===false&&state.viewFrom&&state.viewFrom.moved===false,'designer '+device+': the view stands where the designer put its camera (no building.json over the model)',{plan:state.plan,viewFrom:state.viewFrom});
      const wall=await ahead(NEAR.eye,NEAR.yaw,1);record.wallAtStart=wall;
      check(wall&&wall.t>=.2&&wall.t<.55&&/wall/i.test(wall.hit),'designer '+device+': from that camera a wall stands '+(wall&&wall.t)+' m ahead, nearer than the eye\'s 60 cm',wall);
      await press('تجوّل بالداخل');await rest();
      const start=await walk();record.start={feet:start.feet,yaw:start.yaw,turned:start.turned,walkFrom:start.walkFrom};
      check(start.walkFrom==='camera'&&flat(start.feet,[NEAR.eye[0],0,NEAR.eye[2]])<.01,'designer '+device+': the walk begins where the camera stands',record.start);
      check(Math.abs(start.speed-1.6)<1e-9,'designer '+device+': at the one pace (1.6 m/s)',{speed:start.speed});
      await forward(page,phone,2000);await rest();const moved=await walk();record.afterForward={feet:moved.feet,steps:moved.steps};
      const gone=flat(start.feet,moved.feet);
      check(gone>=1,'designer '+device+': '+(phone?'the pad':'W')+' walks the walker on ('+gone.toFixed(2)+' m in 2 s)',record.afterForward);
      const turned=turnOf(start.yaw,NEAR.yaw);
      check(turned>.01&&turned<=Math.PI/2+1e-6&&Math.abs(Math.abs(start.turned||0)-turned)<1e-6,'designer '+device+': it turns off the wall, no more than a quarter turn ('+(turned*180/Math.PI).toFixed(1)+'°)',record.start);
      const open=await ahead(start.camera,start.yaw,1.1);
      check(!open,'designer '+device+': with room to walk ahead (nothing within 1.1 m at eye height)',open);
      const stopped=await walkToStop(page,phone,walk);await rest();
      const next=await ahead(stopped.camera,stopped.yaw,1.5);record.stopped={feet:stopped.feet,ahead:next};
      check(next&&next.t>=.55,'designer '+device+': walked on to the next wall, the eye still stops '+(next&&next.t)+' m short of it (60 cm)',record.stopped);
    },endWalk);
    await section('designer '+device+': a walk with room ahead keeps its heading',async()=>{
      await press('المجلس');const view=(await inspect()).viewFrom;
      await press('تجوّل بالداخل');await rest();const start=await walk();
      const yaw=Math.atan2(-view.direction[0],-view.direction[2]);record.kept={yaw:start.yaw,turned:start.turned,view:yaw};
      check(!start.turned&&turnOf(start.yaw,yaw)<1e-9,'designer '+device+': «المجلس» begins as the designer looked',record.kept);
    },endWalk);
    await section('designer '+device+': no page errors',async()=>check(errors.length===0,'designer '+device+': no page errors',errors));
  }finally{await context.close();}
}

async function approved(browser){
  const {context,page,errors}=await open(browser,false);page.setDefaultTimeout(15000);
  try{
    await page.evaluate(async({bytes,revision,receipt})=>{
      const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,{receipt,quality:'low'});
    },{bytes:approvedBytes,revision:fixture.revision,receipt:fixture.receipt});
    const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect());
    const ahead=(eye,yaw,far)=>firstAhead(page,'acsViewer',eye,yaw,far);
    const walk=async()=>{const s=await inspect();return {...s.walk,camera:s.camera};};
    const settle=()=>page.waitForFunction(()=>!document.getElementById('cwViewer').acsViewer.activeAnimation,null,{timeout:60000});
    const rest=()=>page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
    const record=evidence.approved,endWalk=async()=>{if((await inspect()).walk.active){await page.keyboard.press('Escape');await settle();await page.waitForTimeout(300);}};
    await section('approved: a walk that begins facing a wall walks on',async()=>{
      await page.locator('[data-view="interior"]').click();await settle();await page.waitForTimeout(300);
      // Look around «داخل الفراغ» with the mouse (the view turns about its room) until a wall
      // stands 25 to 50 cm ahead of the eye, nothing nearer, and the eye faces it square (its
      // walls are along x and z, within 3°): keepSight slides a walker along a wall it meets
      // aslant, but not one it faces square, where W alone went nowhere.
      const box=await page.locator('#cwViewer canvas').boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2;
      const facing=async()=>{
        const s=await inspect(),yaw=Math.atan2(-(s.target[0]-s.camera[0]),-(s.target[2]-s.camera[2]));
        if(Math.min(Math.abs(Math.sin(yaw)),Math.abs(Math.cos(yaw)))>.05||await ahead(s.camera,yaw,.22))return null;
        const wall=await ahead(s.camera,yaw,.5);return wall&&/^(WALL|WINDOW)\|/.test(wall.hit)?{camera:s.camera,yaw,wall}:null;
      };
      let found=null;
      await page.mouse.move(x,y);await page.mouse.down();
      try{for(let k=1;k<=480&&!found;k++){await page.mouse.move(x+k*2,y);found=await facing();}}finally{await page.mouse.up();}
      record.view=found;
      check(found,'approved: «داخل الفراغ» turned with the mouse until a wall stands '+(found&&found.wall.t)+' m ahead of the eye, faced square',found);
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();
      const start=await walk();record.start={feet:start.feet,yaw:start.yaw,turned:start.turned};
      check(flat(start.feet,found.camera)<.01,'approved: «تجوّل» begins where the view stood',record.start);
      check(Math.abs(start.speed-1.6)<1e-9,'approved: at the one pace (1.6 m/s)',{speed:start.speed});
      await forward(page,false,2000);await rest();const moved=await walk();record.afterForward={feet:moved.feet,steps:moved.steps};
      const gone=flat(start.feet,moved.feet);
      check(gone>=1,'approved: W walks the walker on ('+gone.toFixed(2)+' m in 2 s)',record.afterForward);
      const turned=turnOf(start.yaw,found.yaw);
      check(turned>.01&&turned<=Math.PI/2+1e-6&&Math.abs(Math.abs(start.turned||0)-turned)<1e-6,'approved: it turns off the wall, no more than a quarter turn ('+(turned*180/Math.PI).toFixed(1)+'°)',record.start);
      const open=await ahead([start.feet[0],found.camera[1],start.feet[2]],start.yaw,.6);
      check(!open,'approved: its eye 60 cm clear of what stands ahead along that heading',open);
    },endWalk);
    await section('approved: a walk with room ahead keeps its heading',async()=>{
      await page.locator('[data-view="interior"]').click();await settle();await page.waitForTimeout(200);
      const s=await inspect(),yaw=Math.atan2(-(s.target[0]-s.camera[0]),-(s.target[2]-s.camera[2]));
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();const start=await walk();
      record.kept={yaw:start.yaw,turned:start.turned,view:yaw};
      check(!start.turned&&turnOf(start.yaw,yaw)<1e-6,'approved: «داخل الفراغ» as it is begins as it looks',record.kept);
      await page.keyboard.press('Escape');await page.waitForTimeout(300);
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();await rest();const door=await walk();
      check(!door.turned,'approved: from outside the entrance door it begins facing the door, as it did',{feet:door.feet,yaw:door.yaw,turned:door.turned});
    },endWalk);
    await section('approved: no page errors',async()=>check(errors.length===0,'approved: no page errors',errors));
  }finally{await context.close();}
}

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  await designer(browser,false);await designer(browser,true);await approved(browser);
}catch(error){console.error(error);results.push({ok:false,label:'run'});}
finally{await browser?.close();}
  const out=process.env.ACS_WALK_START_OUTPUT;if(out){fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,'walk-start-evidence.json'),JSON.stringify({results,evidence},null,1));}
  const failed=results.filter(r=>!r.ok);
  console.log('WALK START: '+(results.length-failed.length)+' passed, '+failed.length+' failed'+(failed.length?' ('+failed.map(r=>r.label).join('; ')+')':''));
  if(failed.length)process.exitCode=1;
})();
