'use strict';
// Launch round 4: the signed-in 3D viewers (the designer's model, which opens first after
// approval, and the approved model), on the tester's villa (r4_viewers_fixture.py).
//   L3-9  walked into a wall, the designer's walk stood 30 cm from it and the whole view was
//         the wall: the eye now stops WALK_SIGHT (60 cm) short of it, far beyond the near plane.
//   L4-5  the designer's walk walked at 2 m/s and Esc did not leave it; all three walks walk at
//         WALK_SPEED (1.6 m/s) and leave on Esc (ui/walk-rules.mjs).
//   Room tap: a tap on a room opened nothing in the designer's model and an element's card
//         («جدار · …») in the approved model; both open the room's card now, as the visitor's
//         tour does: its name, storey, area and clear size.
//   L4-4  an interior view stood where the designer's camera stood: «الصالة», 15 cm from a
//         wall and facing it, was one flat colour. It now stands in its room, clear of the
//         walls and the pieces, with the room ahead, on the lens of eye height.
//   Round 5 (north): seen from above, both viewers show the sheets' north, «ش» and its arrow,
//         in the corner, pointing where the plan's top (-z) is on the screen and turning with
//         an orbit, readable on a 393 px phone; looking across, none.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),PW=require('../../tools/pw_chromium.js');
const ROOT=path.resolve(__dirname,'../..'),PUB=path.join(ROOT,'public');
const output=fs.mkdtempSync(path.join(os.tmpdir(),'acs-r4-viewers-'));
execFileSync(process.env.PYTHON||'python',['tests/remediation/r4_viewers_fixture.py',output],{cwd:ROOT,stdio:'inherit'});
const fixture=JSON.parse(fs.readFileSync(path.join(output,'r4-viewers.json'),'utf8'));
const glb=[...fs.readFileSync(path.join(output,fixture.glb))],gltf=[...fs.readFileSync(path.join(output,fixture.gltf))];
const HOST='r4-viewers.test';
const html=`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/app/styles/connected-workspace.css">
<script type="importmap">{"imports":{"three":"/vendor/three@0.160.0/build/three.module.js","three/addons/":"/vendor/three@0.160.0/examples/jsm/"}}</script>
</head><body><main id="designWorkspace"><div id="cwViewer"></div></main></body></html>`;
// The men's majlis: level_0_majlis_1, 1.5..7.45 x 9..14.7, clear 5.75 x 5.5 (the server's sizes).
const MAJLIS={x:4.475,z:11.85,name:'مجلس الرجال',area:'31.63 م²',size:'5.75 × 5.5 م'};
const LIVING={x0:9.1,x1:15.3,z0:9.5,z1:14.7};   // «الصالة العائلية», where «الصالة» stands
const results=[];
const check=(ok,label,detail)=>{if(!ok)throw new assert.AssertionError({message:label+(detail===undefined?'':': '+JSON.stringify(detail))});results.push({ok:true,label});console.log('PASS '+label);};
// Each finding is its own section: one that fails is reported and the next still runs.
const section=async(name,body)=>{try{await body();}catch(error){results.push({ok:false,label:name});console.log('FAIL '+name+': '+String(error.message||error).split('\n')[0].slice(0,400));}};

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
// Where a model point is on the screen, from the view's state ({camera, target, fov, aspect}).
const onScreen=(page,point,key)=>page.evaluate(async([point,key])=>{
  const THREE=await import('three'),v=document.getElementById('cwViewer')[key],s=v.inspect(),camera=new THREE.PerspectiveCamera(s.fov,s.aspect,.05,5000);
  camera.position.fromArray(s.camera);camera.lookAt(new THREE.Vector3(...s.target));camera.updateMatrixWorld(true);
  const p=new THREE.Vector3(...point).project(camera),box=document.querySelector('#cwViewer canvas').getBoundingClientRect();
  return {x:box.left+(p.x+1)/2*box.width,y:box.top+(1-p.y)/2*box.height,inView:Math.abs(p.x)<.95&&Math.abs(p.y)<.95&&p.z<1};
},[point,key]);
const tap=async(page,phone,at)=>{if(phone)await page.touchscreen.tap(at.x,at.y);else await page.mouse.click(at.x,at.y);await page.waitForTimeout(300);};
// How varied the canvas is (a flat colour is about 0 to 4).
const spread=async page=>page.evaluate(async bytes=>{
  const bitmap=await createImageBitmap(new Blob([new Uint8Array(bytes)],{type:'image/png'})),c=new OffscreenCanvas(bitmap.width,bitmap.height),g=c.getContext('2d');
  g.drawImage(bitmap,0,0);const d=g.getImageData(0,0,c.width,c.height).data;let s=0,s2=0,n=0;
  for(let i=0;i<d.length;i+=16){const v=(d[i]+d[i+1]+d[i+2])/3;s+=v;s2+=v*v;n++;}const m=s/n;return Math.sqrt(Math.max(0,s2/n-m*m));
},[...await page.locator('#cwViewer canvas').screenshot()]);
const cardShown=page=>page.evaluate(()=>{const card=document.querySelector('#cwViewer .cw-room-card');return card&&!card.hidden?card.textContent:null;});
// Round 5: the north marker as drawn, and where the plan's north (-z, turned by `turn` degrees
// clockwise) is on the screen, from the view's own camera.
const northShown=page=>page.evaluate(()=>{
  const m=document.querySelector('#cwViewer .acs-north-marker');if(!m||m.hidden)return null;
  const r=m.getBoundingClientRect(),s=m.parentElement.getBoundingClientRect(),letter=m.querySelector('text'),l=letter.getBoundingClientRect(),c=m.querySelector('circle').getBoundingClientRect();
  return {left:Math.round(r.left-s.left),top:Math.round(r.top-s.top),width:Math.round(r.width),height:Math.round(r.height),inside:r.left>=s.left&&r.right<=s.right&&r.top>=s.top&&r.bottom<=s.bottom,
    letter:letter.textContent,letterPx:Math.round(l.height),letterOutside:Math.hypot(l.x+l.width/2-(c.x+c.width/2),l.y+l.height/2-(c.y+c.height/2))>c.width/2-1,
    angle:Number(m.dataset.angle),label:m.getAttribute('aria-label')};
});
const northExpected=(page,key,turn=0)=>page.evaluate(async([key,turn])=>{
  const THREE=await import('three'),s=document.getElementById('cwViewer')[key].inspect(),camera=new THREE.PerspectiveCamera(s.fov,s.aspect,.05,5000);
  camera.position.fromArray(s.camera);camera.lookAt(new THREE.Vector3(...s.target));camera.updateMatrixWorld(true);
  const t=turn*Math.PI/180,at=new THREE.Vector3(...s.target),a=at.clone().project(camera),b=at.clone().add(new THREE.Vector3(Math.sin(t),0,-Math.cos(t))).project(camera);
  return Math.atan2((b.x-a.x)*s.aspect,b.y-a.y)*180/Math.PI;
},[key,turn]);
const sameTurn=(a,b)=>Math.abs(((a-b+540)%360)-180)<=2;
const orbitDrag=async page=>{const box=await page.locator('#cwViewer canvas').boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2;
  await page.mouse.move(x,y);await page.mouse.down();for(let i=1;i<=8;i++)await page.mouse.move(x+i*15,y);await page.mouse.up();await page.waitForTimeout(700);};
const SHOTS=process.env.ACS_R5_SHOTS||null;
const shot=async(page,name)=>{if(!SHOTS)return;fs.mkdirSync(SHOTS,{recursive:true});await page.screenshot({path:path.join(SHOTS,name)});};
async function northFromAbove(page,phone,key,who,fromAbove,across){
  const device=phone?'phone':'desktop';
  if(phone)await page.setViewportSize({width:393,height:852});
  await fromAbove();await page.waitForTimeout(600);
  let shown=await northShown(page),want=await northExpected(page,key);
  check(shown&&shown.letter==='ش'&&/^الشمال \(ش\)/.test(shown.label),who+' '+device+': from above, the sheets\' north «ش» is shown',shown);
  check(shown.inside&&shown.width===64&&shown.left<=12&&shown.top<=12,who+' '+device+': in the stage\'s top left corner, 64 px',shown);
  check(shown.letterPx>=11&&shown.letterOutside,who+' '+device+': «ش» readable ('+shown.letterPx+' px) beyond the arrow\'s disc',shown);
  check(sameTurn(shown.angle,want),who+' '+device+': the arrow points where the plan\'s north is on the screen ('+shown.angle+'°, the camera says '+want.toFixed(1)+'°)',{shown:shown.angle,want});
  const state=await page.evaluate(key=>document.getElementById('cwViewer')[key].inspect(),key);
  await shot(page,who+'-top-'+device+'.png');
  await orbitDrag(page);
  const turned=await northShown(page);want=await northExpected(page,key);
  check(turned&&Math.abs(turned.angle-shown.angle)>5&&sameTurn(turned.angle,want),who+' '+device+': an orbit turns it with the camera ('+shown.angle+'° → '+turned?.angle+'°)',{before:shown.angle,after:turned?.angle,want});
  await shot(page,who+'-top-orbit-'+device+'.png');
  await across();await page.waitForTimeout(600);
  check(await northShown(page)===null,who+' '+device+': looking across, no north marker');
  return state;
}

async function designer(browser,phone){
  const {context,page,errors}=await open(browser,phone);page.setDefaultTimeout(10000);
  const device=phone?'phone':'desktop';
  try{
    await page.evaluate(async([bytes,building])=>{
      const {showDesignerModel}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showDesignerModel(document.getElementById('cwViewer'),new Uint8Array(bytes),{quality:'low',building,onFailure:message=>{window.failure=message;}});
    },[glb,fixture.building]);
    const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsDesignerViewer.inspect());
    const sight=(from,to)=>page.evaluate(([a,b])=>document.getElementById('cwViewer').acsDesignerViewer.sight(a,b),[from,to]);
    const press=async name=>{await page.getByRole('button',{name,exact:true}).click();await page.waitForTimeout(200);};
    await page.waitForFunction(()=>document.getElementById('cwViewer').acsDesignerViewer?.inspect().staging,null,{timeout:30000});

    await section('designer '+device+': room tap',async()=>{
      // The ground floor from above, a tap on the men's majlis.
      await press('الأرضي');
      const at=await onScreen(page,[MAJLIS.x,.05,MAJLIS.z],'acsDesignerViewer');
      check(at.inView,'designer '+device+': the majlis is in the ground floor view',at);
      await tap(page,phone,at);
      const card=(await inspect()).roomCard;
      check(card?.name===MAJLIS.name&&card?.floor==='الدور الأرضي','designer '+device+': the first tap on a room opens its card',card);
      check(card.area===MAJLIS.area&&card.size===MAJLIS.size&&/صافية بين أوجه الجدران/.test(card.basis),'designer '+device+': the card gives the clear size and area, as the visitor\'s card does',card);
      const text=await cardShown(page);
      check(text&&text.includes(MAJLIS.name)&&text.includes('المساحة')&&text.includes(MAJLIS.area),'designer '+device+': the card is on screen',text);
      if(!phone){await page.keyboard.press('Escape');await page.waitForTimeout(150);check(!(await cardShown(page)),'designer: Esc closes the card');}
      else{await page.getByRole('button',{name:'إغلاق بطاقة الغرفة'}).click();check(!(await cardShown(page)),'designer phone: ✕ closes the card');}
    });
    await press('المنظر العام');

    await section('designer '+device+': L4-4 interior view',async()=>{
      await press('الصالة');const state=await inspect();
      const [ex,ey,ez]=state.camera,dir=[state.target[0]-ex,0,state.target[2]-ez],flat=Math.hypot(dir[0],dir[2])||1;
      check(ex>LIVING.x0+.55&&ex<LIVING.x1-.55&&ez>LIVING.z0+.55&&ez<LIVING.z1-.55,'designer '+device+': «الصالة» stands inside its room, clear of its walls',state.camera);
      let ahead=null;for(let t=.1;t<=1.5&&!ahead;t+=.1){const hit=await sight(state.camera,[ex+dir[0]/flat*t,ey,ez+dir[2]/flat*t]);if(hit&&hit!=='ceiling')ahead={t:+t.toFixed(1),hit};}
      check(!ahead,'designer '+device+': «الصالة» has the room ahead, nothing within 1.5 m',ahead);
      check(state.fov===(state.aspect<1?70:60),'designer '+device+': an interior view has the lens of eye height',{fov:state.fov,aspect:state.aspect});
      await page.waitForTimeout(300);const varied=await spread(page);
      check(varied>8,'designer '+device+': «الصالة» is not one flat colour (spread '+varied.toFixed(1)+')',{spread:+varied.toFixed(1)});
      // A camera that stands well is kept as the designer put it.
      await press('مجلس الرجال');const kept=await inspect();
      check(kept.viewFrom?.moved===false,'designer '+device+': «مجلس الرجال» is kept where the designer put it',kept.viewFrom);
    });
    await press('المنظر العام');
    if(!phone){
      let state=null;
      await press('تجوّل بالداخل');
      await page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsDesignerViewer.inspect().walk;return w&&!w.moving;},null,{timeout:60000});
      await section('designer: L4-5 pace',async()=>{
        state=await inspect();
        check(Math.abs(state.walk.speed-1.6)<1e-9,'designer: the walk walks at 1.6 m/s, as the approved model and the tour',{speed:state.walk.speed});
      });
      await section('designer: L3-9 stop short of a wall',async()=>{
        await page.mouse.move(5,5);await page.keyboard.down('KeyW');
        let last=await inspect(),still=0;const began=Date.now();
        while(Date.now()-began<40000){await page.waitForTimeout(300);const now=await inspect();const moved=Math.hypot(now.walk.feet[0]-last.walk.feet[0],now.walk.feet[2]-last.walk.feet[2]);if(Date.now()-began>1500&&moved<.01){if(++still>=3)break;}else still=0;last=now;}
        await page.keyboard.up('KeyW');await page.waitForTimeout(800);state=await inspect();
        const yaw=state.walk.yaw,look=[-Math.sin(yaw),-Math.cos(yaw)];let wall=null;
        for(let t=.02;t<3&&!wall;t+=.02){const hit=await sight(state.camera,[state.camera[0]+look[0]*t,state.camera[1],state.camera[2]+look[1]*t]);if(hit&&hit!=='ceiling')wall={t:+t.toFixed(2),hit};}
        check(still>=3&&wall,'designer: W walks until something stops the walker',{still,wall,feet:state.walk.feet});
        check(wall.t>=.55&&wall.t>state.near*5,'designer: the eye stops '+wall.t+' m short of the wall (60 cm, far beyond the '+state.near+' m near plane)',{wall,near:state.near,camera:state.camera});
      });
      await section('designer: L4-5 Esc',async()=>{
        await page.keyboard.press('Escape');await page.waitForTimeout(300);state=await inspect();
        check(state.walking===false,'designer: Esc leaves the walk on a computer',{walking:state.walking});
      });
    }
    await section('designer '+device+': round 5 north from above',async()=>{
      await northFromAbove(page,phone,'acsDesignerViewer','designer',()=>press('الأرضي'),()=>press('المنظر العام'));
      check((await inspect()).north?.shown===false,'designer '+device+': inspect() says it is hidden',(await inspect()).north);
      if(await page.getByRole('button',{name:'من أعلى',exact:true}).count()){
        await press('من أعلى');await page.waitForTimeout(500);const top=await northShown(page),want=await northExpected(page,'acsDesignerViewer');
        check(top&&sameTurn(top.angle,want),'designer '+device+': «من أعلى» shows it too',{top,want});await press('المنظر العام');
      }
    });
    await section('designer '+device+': no page errors',async()=>check(errors.length===0,'designer '+device+': no page errors',errors));
  }finally{await context.close();}
}

async function approved(browser,phone){
  const {context,page,errors}=await open(browser,phone);page.setDefaultTimeout(10000);
  const device=phone?'phone':'desktop';
  try{
    await page.evaluate(async({bytes,revision,options})=>{
      const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
      window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,options);
    },{bytes:gltf,revision:fixture.revision,options:{projections:fixture.projections,receipt:fixture.receipt,roomSizes:fixture.room_sizes.clear,quality:'low'}});
    const inspect=()=>page.evaluate(()=>document.getElementById('cwViewer').acsViewer.inspect());
    await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption('0');await page.waitForTimeout(300);
    await page.locator('[data-view="aerial"]').click();await page.waitForTimeout(1200);
    const at=await onScreen(page,[MAJLIS.x,.05,MAJLIS.z],'acsViewer');
    await section('approved '+device+': room tap',async()=>{
      check(at.inView,'approved '+device+': the majlis is in the ground floor view from above',at);
      await tap(page,phone,at);
      const card=(await inspect()).roomCard;
      check(card?.name===MAJLIS.name&&card?.floor==='الدور الأرضي','approved '+device+': the first tap on a room opens its card',card);
      check(card.area===MAJLIS.area&&card.size===MAJLIS.size&&/صافية بين أوجه الجدران/.test(card.basis),'approved '+device+': with its clear size and area',card);
      check((await cardShown(page))?.includes(MAJLIS.name),'approved '+device+': the card is on screen');
      // The element's card is one button away, as on the tour.
      await page.getByRole('button',{name:'تفاصيل هندسية',exact:true}).click();await page.waitForTimeout(200);
      const inspector=await page.evaluate(()=>{const node=document.querySelector('#cwViewer .av-inspector');return node&&!node.hidden?node.textContent:null;});
      check(!(await cardShown(page))&&inspector&&inspector.includes('·'),'approved '+device+': «تفاصيل هندسية» shows the element\'s card',inspector);
      if(!phone){
        await tap(page,false,at);await page.keyboard.press('Escape');await page.waitForTimeout(150);
        check(!(await cardShown(page))&&(await inspect()).roomCard===null,'approved: Esc closes the room card');
      }
    });
    if(!phone)await section('approved: L4-5 pace and Esc',async()=>{
      await page.getByRole('button',{name:'تجوّل',exact:true}).click();
      await page.waitForFunction(()=>{const w=document.getElementById('cwViewer').acsViewer.inspect().walk;return w.active&&!w.moving;},null,{timeout:60000});
      const state=await inspect();
      check(Math.abs(state.walk.speed-1.6)<1e-9,'approved: the walk walks at 1.6 m/s',{speed:state.walk.speed});
      await page.keyboard.press('Escape');await page.waitForTimeout(300);
      check((await inspect()).walk.active===false,'approved: Esc leaves the walk');
    });
    await section('approved '+device+': round 5 north from above',async()=>{
      await page.locator('select[aria-label="الدور المعروض في المجسّم"]').selectOption('all');await page.waitForTimeout(300);
      await northFromAbove(page,phone,'acsViewer','approved',()=>page.locator('[data-view="aerial"]').click(),()=>page.locator('[data-view="exterior"]').click());
      const north=(await inspect()).presentation?.north;
      check(north&&north.shown===false&&north.northDeg===0,'approved '+device+': its telemetry says hidden, the plan\'s top as north',north);
      if(!phone){
        // A north the owner stated for his drawing (the review packet's plan_north_deg): «right».
        await page.evaluate(async({bytes,revision,options})=>{
          window.dispose?.();const {showApprovedGLTF}=await import('/app/ui/approved-viewer.mjs');
          window.dispose=await showApprovedGLTF(document.getElementById('cwViewer'),new Uint8Array(bytes),revision,options);
        },{bytes:gltf,revision:fixture.revision,options:{projections:fixture.projections,receipt:fixture.receipt,roomSizes:fixture.room_sizes.clear,quality:'low',planNorthDeg:90}});
        // The viewer was just rebuilt: wait for the marker to be drawn from above (a slow CI
        // runner once read it hidden after a fixed 1.2 s), then let the camera settle.
        await page.locator('[data-view="aerial"]').click();
        await page.waitForFunction(()=>{const m=document.querySelector('#cwViewer .acs-north-marker');return !!m&&!m.hidden&&Number.isFinite(Number(m.dataset.angle));},null,{timeout:30000}).catch(()=>{});
        await page.waitForTimeout(600);
        const shown=await northShown(page),want=await northExpected(page,'acsViewer',90);
        check(shown&&sameTurn(shown.angle,want),'approved: a stated north on the right of the plan turns the arrow a quarter ('+shown?.angle+'°, the camera says '+want.toFixed(1)+'°)',{shown,want});
      }
    });
    await section('approved '+device+': no page errors',async()=>check(errors.length===0,'approved '+device+': no page errors',errors));
  }finally{await context.close();}
}

(async()=>{let browser;try{
  browser=await PW.launch({headless:true,args:['--no-sandbox','--enable-unsafe-swiftshader']});
  await designer(browser,false);await designer(browser,true);
  await approved(browser,false);await approved(browser,true);
}catch(error){console.error(error);results.push({ok:false,label:'run'});}
finally{await browser?.close();}
  const failed=results.filter(r=>!r.ok);
  console.log('R4 VIEWERS: '+(results.length-failed.length)+' passed, '+failed.length+' failed'+(failed.length?' ('+failed.map(r=>r.label).join('; ')+')':''));
  if(failed.length)process.exitCode=1;
})();
