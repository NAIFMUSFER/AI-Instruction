import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Audit UX3D-08 and UX3D-09, the approved viewer's AR and VR (public/app/ui/approved-viewer.mjs).
// UX3D-08: the iPhone AR file was made in the phone's memory with no bound. A model past the
// triangle bound is refused before it is made, and a file past the byte bound is not opened;
// both say so and point to the design files. UX3D-09: a failed start read «تعذّر بدء ضعه
// أمامك (AR)…»; AR had no way out on the camera view; a session whose start failed left the
// scene hidden. Each mode now says what failed in plain words, AR shows «إنهاء الواقع المعزز»
// over the camera view where the browser allows it, and a failed start restores the page.
const source=fs.readFileSync('public/app/ui/approved-viewer.mjs','utf8');
const constant=name=>{const line=source.split('\n').find(l=>l.includes('export const '+name));assert.ok(line,name+' is found');return line;};
const bounds=vm.runInNewContext(constant('USDZ_MAX_TRIANGLES').replace('export const ','').replace(/;$/,'')+';({USDZ_MAX_TRIANGLES,USDZ_MAX_BYTES})');
assert.deepEqual({...bounds},{USDZ_MAX_TRIANGLES:1500000,USDZ_MAX_BYTES:64*1024*1024});
const xrStart=source.indexOf('export const XR_FAILURE='),xrEnd=source.indexOf('};',xrStart)+2;
const XR_FAILURE=vm.runInNewContext('('+source.slice(xrStart,xrEnd).replace('export const XR_FAILURE=','').replace(/;$/,'')+')');
for(const [mode,word] of [['immersive-ar','الواقع المعزز'],['immersive-vr','الواقع الافتراضي']]){
  assert.ok(XR_FAILURE[mode].startsWith('تعذّر بدء '+word+' على هذا الجهاز.'),mode);
  assert.ok(!/ضعه|نظارة|\(AR\)|\(VR\)/.test(XR_FAILURE[mode]),'no button words in the sentence: '+mode);
}
assert.ok(source.includes('options.onFailure?.(XR_FAILURE[mode])'),'the failure is told in those words');
console.log('PASS: AR and VR failures say what failed in plain words (audit UX3D-09)');

// ── The iPhone AR file ──
const u0=source.indexOf('  async function designerUSDZ(){'),u1=source.indexOf('return usdzUrl;\n  }',u0)+'return usdzUrl;\n  }'.length;
assert.ok(u0>0&&u1>u0,'the AR file maker is found');
const usdz=({triangles,bytes,instances=1})=>{
  const made=[];
  const mesh={isMesh:true,isInstancedMesh:instances>1,count:instances,geometry:{index:{count:triangles/instances*3}}};
  const copy={scale:{setScalar(){}},position:{set(){}},traverse:fn=>{fn({});fn(mesh);}};
  class USDZExporter{async parse(){made.push('parsed');return {byteLength:bytes};}}
  const context=vm.createContext({usdzUrl:null,size:{x:20,z:30},center:{x:0,z:0},floor:0,made,
    USDZ_MAX_TRIANGLES:bounds.USDZ_MAX_TRIANGLES,USDZ_MAX_BYTES:bounds.USDZ_MAX_BYTES,
    THREE:{Group:class{add(){}updateMatrixWorld(){}}},surfaces:{withSource:fn=>fn()},gltf:{scene:{clone:()=>copy}},
    stub:async()=>({USDZExporter}),Blob:class{},URL:{createObjectURL:()=>'blob:ar'},Object,Error,Math});
  vm.runInContext(source.slice(u0,u1).replace("await import('three/addons/exporters/USDZExporter.js')",'await stub()')+'\nglobalThis.designerUSDZ=designerUSDZ;',context);
  return context.designerUSDZ().then(url=>({url,made}),error=>({error,made}));
};
{
  const small=await usdz({triangles:90000,bytes:4e6});
  assert.equal(small.url,'blob:ar','a usual model opens in AR');
  const many=await usdz({triangles:bounds.USDZ_MAX_TRIANGLES+3});
  assert.equal(many.error?.tooLarge,true,'too many triangles');
  assert.equal(many.made.length,0,'refused before the file is made');
  const instanced=await usdz({triangles:2000000,instances:400,bytes:1e6});
  assert.equal(instanced.error?.tooLarge,true,'repeated furniture counts each copy');
  const heavy=await usdz({triangles:100000,bytes:bounds.USDZ_MAX_BYTES+1});
  assert.equal(heavy.error?.tooLarge,true,'a file past the byte bound is not opened');
}
assert.ok(source.includes("error?.tooLarge?'المجسّم أكبر من أن يُفتح في الواقع المعزز على هذا الجهاز. يمكنك تنزيله من ملفات التصميم.'"),'a model too large says so and where to get it');
console.log('PASS: the iPhone AR file is bounded before and after it is made, and a refusal points to the design files (audit UX3D-08)');

// ── Starting AR or VR ──
const x0=source.indexOf('  async function enterXR(mode){'),x1=source.indexOf('renderer.setAnimationLoop(()=>renderer.render(scene,camera));\n  }',x0)+'renderer.setAnimationLoop(()=>renderer.render(scene,camera));\n  }'.length;
assert.ok(x0>0&&x1>x0,'the XR start is found');
const xr=async(mode,{request='ok',setSession='ok',features=['local-floor','dom-overlay'],current=()=>true}={})=>{
  const body=[],asked=[],log=[];let ended=0,endListener=null;
  const el=()=>({style:{},children:[],append(...n){this.children.push(...n);},remove(){const i=body.indexOf(this);if(i>=0)body.splice(i,1);}});
  const session={enabledFeatures:features,end:async()=>{ended++;endListener?.();},addEventListener:(type,fn)=>{if(type==='end')endListener=fn;}};
  const v=()=>({clone(){return v();},copy(){},set(){},setScalar(){}});
  const context=vm.createContext({mode,current,disposed:false,walk:null,stopWalk(){},refiner:{pause(){}},insideCamera:null,size:{x:20,z:30},center:{x:0,z:0},floor:0,
    presentation:{visible:true},scene:{background:'sky',fog:'fog'},holder:{position:v(),scale:v()},camera:{},
    THREE:{Vector3:class{}},resize(){},home(){log.push('home');},
    document:{createElement:el,body:{append:n=>body.push(n)}},
    navigator:{xr:{requestSession:async(m,o)=>{asked.push([m,o]);if(request!=='ok')throw new Error('NotSupportedError');return session;}}},
    renderer:{xr:{enabled:false,setReferenceSpaceType:t=>log.push('space:'+t),setSession:async()=>{if(setSession==='end')return session.end();if(setSession!=='ok')throw new Error('setSession');}},setAnimationLoop:f=>log.push(f?'loop':'stop'),render(){}}});
  vm.runInContext(source.slice(x0,x1)+'\nglobalThis.enterXR=enterXR;',context);
  let error=null;try{await context.enterXR(mode);}catch(e){error=e;}
  return {error,body,asked,log,session,ended:()=>ended,context};
};
{
  const ar=await xr('immersive-ar');
  assert.equal(ar.error,null);
  assert.deepEqual([...ar.asked[0][1].optionalFeatures],['local-floor','dom-overlay'],'AR asks for page content over the camera view');
  assert.equal(ar.asked[0][1].domOverlay.root,ar.body[0],'the way out is that content');
  const leave=ar.body[0].children[0];
  assert.equal(leave.textContent,'إنهاء الواقع المعزز');
  assert.equal(leave.type,'button');
  await leave.onclick();
  assert.equal(ar.ended(),1,'the button ends the session');
  assert.equal(ar.body.length,0,'and leaves no button behind');
  assert.equal(ar.context.presentation.visible,true,'the page is back');
  assert.ok(ar.log.includes('home'));

  const vr=await xr('immersive-vr');
  assert.equal(JSON.stringify(vr.asked[0][1]),JSON.stringify({optionalFeatures:['local-floor']}),'VR asks as before');
  assert.equal(vr.body[0].children[0].textContent,'إنهاء الواقع الافتراضي');
  vr.context.disposed=true;
  await vr.session.end();
  assert.equal(vr.body.length,0);
  assert.ok(!vr.log.includes('home'),'a disposed viewer is not revived on session end');
  const early=await xr('immersive-vr',{setSession:'end'});
  assert.equal(early.error,null);
  assert.equal(early.ended(),1);
  assert.ok(!early.log.includes('loop'),'a session ended during setup never restarts rendering');
  for(const movedAt of [1,2]){
    let check=0;
    const stale=await xr('immersive-vr',{current:()=>++check<movedAt});
    assert.equal(stale.error,null);
    assert.equal(stale.ended(),1,'a late permission or renderer leaves the session');
    assert.equal(stale.body.length,0);
    assert.ok(!stale.log.includes('loop'),'no stale model is rendered');
  }

  const refused=await xr('immersive-ar',{request:'no'});
  assert.ok(refused.error,'a refused start is told');
  assert.equal(refused.body.length,0,'no button is left on the page');
  assert.equal(refused.context.presentation.visible,true,'nothing was hidden');

  const broken=await xr('immersive-vr',{setSession:'no'});
  assert.ok(broken.error);
  assert.equal(broken.ended(),1,'a session that could not start is ended');
  assert.equal(broken.context.presentation.visible,true,'and the page is restored');
  assert.equal(broken.context.scene.background,'sky');

  const noFloor=await xr('immersive-ar',{features:['dom-overlay']});
  assert.ok(noFloor.log.includes('space:local'),'a device without floor tracking still starts');
  assert.ok(ar.log.includes('space:local-floor'));
}
console.log('PASS: AR shows a way out over the camera view, and a failed start restores the page (audit UX3D-09)');
