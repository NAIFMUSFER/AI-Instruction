// Moving around the 3D like the AI photo, in Node (owner 2026-11-30: «يخليها صوره
// بس ما اقدر أتنقل»). The idle refinement's budgets and its life cycle (it waits,
// refines, converges and then draws nothing; input pauses it at once and the scene
// comes back exactly; a new view starts it over; the economy tier has none), the
// planting (deterministic per garden, density by area, clear of paths, pools, the
// building and the wall, within its limits), the plot wall (only with stated gates,
// open at each), the sand, a designer's trees and lawns, the light roof, Fresnel
// glass, and the walker's steps against walls and water.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import * as R from '../../public/app/render/realism.mjs';
import {walkStep,groundUnder,designerGardens,designerCeilings,WALK_EYE,boxAhead,stopShort,WALL_GAP,walkAdvice,keepSight,WALK_SIGHT} from '../../public/app/ui/approved-viewer.mjs';
import {guestKeepSight,GUEST_WALK_SIGHT} from '../../public/app/render/guest-presentation.mjs';

let checks=0;const ok=(value,message)=>{assert.ok(value,message);checks++;};

// 1. Refinement budgets by tier: a desktop more than a phone, the economy tier none.
{
  const high=R.realismTier({override:'high'}).refine,medium=R.realismTier({override:'medium'}).refine;
  ok(high&&medium&&R.realismTier({override:'low'}).refine===null,'refinement on high and medium, off on the economy tier');
  ok(high.samples>medium.samples&&high.perFrame>medium.perFrame&&high.skyMap>medium.skyMap,'a phone gets the lighter budget');
  ok(medium.samples>=16&&medium.seconds<=8&&high.seconds<=10,'bounded in samples and time');
  ok(R.realismTier({software:true}).refine===null,'a software renderer is the economy tier: no refinement');
  const a=R.realismTier({override:'medium'});a.refine.samples=1;ok(R.realismTier({override:'medium'}).refine.samples===medium.samples,'a tier is a copy');
}

// 2. The refiner's life cycle, with a recording renderer (no GPU) and manual frames.
{
  const frames=[];let now=0;
  globalThis.requestAnimationFrame=fn=>{frames.push(fn);return frames.length;};
  globalThis.cancelAnimationFrame=id=>{if(frames[id-1])frames[id-1]=null;};
  const flush=(max=200)=>{let n=0;while(n<max){const i=frames.findIndex(Boolean);if(i<0)break;const fn=frames[i];frames[i]=null;now+=16;fn(now);n++;}return n;};
  const pending=()=>frames.some(Boolean);
  // A refined frame: the samples are drawn in a task of their own, then shown in a display frame.
  const step=async(n=1)=>{for(let i=0;i<n;i++){await new Promise(resolve=>setTimeout(resolve,1));flush(1);}};
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(45,1.33,.1,500);camera.position.set(30,20,30);camera.lookAt(0,0,0);camera.updateMatrixWorld();
  const box=new THREE.Mesh(new THREE.BoxGeometry(10,4,10),new THREE.MeshStandardMaterial({envMapIntensity:.75}));scene.add(box);
  const glass=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial({envMapIntensity:1.3}));scene.add(glass);
  const sun=new THREE.DirectionalLight(0xffffff,3);sun.castShadow=true;scene.add(sun,sun.target);
  const bounds=new THREE.Box3().setFromObject(box),direction=R.sunDirection(R.solarPosition());R.fitShadow(sun,bounds,direction,2048);
  const hemisphere=new THREE.HemisphereLight(0xffffff,0x888888,.3);scene.add(hemisphere);
  const blob=new THREE.Object3D();scene.add(blob);
  const renders=[];
  const renderer={extensions:{has:()=>true},capabilities:{maxTextureSize:4096,maxSamples:4},toneMappingExposure:.85,shadowMap:{autoUpdate:false,needsUpdate:false},
    getDrawingBufferSize:v=>v.set(64,48),setRenderTarget(){},render(target){renders.push(target===scene?'scene':'quad');}};
  const snapshot=()=>JSON.stringify({sun:sun.position.toArray(),target:sun.target.position.toArray(),cam:[sun.shadow.camera.left,sun.shadow.camera.right,sun.shadow.camera.top,sun.shadow.camera.bottom,sun.shadow.camera.near,sun.shadow.camera.far],
    bias:[sun.shadow.bias,sun.shadow.normalBias],map:sun.shadow.mapSize.x,env:[box.material.envMapIntensity,glass.material.envMapIntensity],hemi:hemisphere.intensity,children:scene.children.length,blob:blob.visible,auto:renderer.shadowMap.autoUpdate,
    view:camera.view?.enabled||false,projection:camera.projectionMatrix.elements.map(v=>+v.toFixed(9))});
  const before=snapshot();
  let tier=R.realismTier({override:'medium'});tier.refine={...tier.refine,samples:6,perFrame:1,seconds:60,delay:0};
  let runnable=true;const states=[];
  const refiner=R.createRefiner({renderer,scene,camera,sun,bounds,lights:[hemisphere],tier:()=>tier,canRun:()=>runnable,hide:()=>[blob],onChange:state=>states.push(state)});
  assert.equal(refiner.state,'idle');checks++;
  refiner.schedule();assert.equal(refiner.state,'waiting');checks++;
  await new Promise(resolve=>setTimeout(resolve,5));
  assert.equal(refiner.state,'refining','it begins once the delay has passed');checks++;
  ok(scene.children.length===before.length||scene.children.some(child=>child.isDirectionalLight&&child!==sun),'the sampled form adds the shadowed sky light');
  ok(!blob.visible,'realtime helpers (contact shadows) are hidden while sampling');
  await step(2);const mid=refiner.inspect();ok(mid.samples===2&&mid.frames===2,'one sample per frame on a phone budget: '+JSON.stringify(mid));
  // Input: pause at once, the scene back exactly, the samples kept.
  refiner.pause();assert.equal(refiner.state,'paused');assert.equal(snapshot(),before,'a pause restores the sun, its shadow camera, the light and reflection strengths, the helpers and the camera');checks+=2;
  ok(!pending(),'nothing is left running after a pause');
  const scenes=renders.filter(r=>r==='scene').length;
  refiner.schedule();await new Promise(resolve=>setTimeout(resolve,5));
  assert.equal(refiner.state,'refining');checks++;
  flush(1);
  ok(refiner.inspect().samples===3&&renders.filter(r=>r==='scene').length===scenes+1,'a resume continues where it stopped (no new base frame)');
  for(let i=0;i<50&&refiner.state==='refining';i++)await step();
  assert.equal(refiner.state,'converged');assert.equal(refiner.inspect().samples,6);checks+=2;
  assert.equal(snapshot(),before,'converged: the scene is exactly as it was');checks++;
  ok(!pending(),'converged: no frame is requested any more (no idle render loop)');
  const quiet=renders.length;await new Promise(resolve=>setTimeout(resolve,20));flush();ok(renders.length===quiet,'nothing is drawn while idle');
  refiner.schedule();ok(refiner.state==='converged'&&!pending(),'a converged view is not refined again');
  refiner.pause();ok(refiner.state==='converged','input over a converged view keeps it');
  // A new live frame: start over.
  refiner.invalidate();ok(refiner.state==='idle'&&refiner.inspect().samples===0,'a new view discards the samples');
  // Not runnable (a still, a hidden page, a walker moving): it does not start.
  runnable=false;refiner.schedule();await new Promise(resolve=>setTimeout(resolve,5));ok(refiner.state==='idle'&&!pending(),'it does not start while the viewer cannot draw');
  runnable=true;
  // The economy tier: off, and schedule does nothing.
  tier=R.realismTier({override:'low'});refiner.invalidate();refiner.schedule();
  ok(refiner.state==='off'&&refiner.inspect().target===0,'off on the economy tier');await new Promise(resolve=>setTimeout(resolve,5));ok(!pending()&&snapshot()===before,'and nothing happens');
  refiner.dispose();ok(states.includes('waiting')&&states.includes('refining')&&states.includes('converged'),'states reported: '+states.join(','));
  delete globalThis.requestAnimationFrame;delete globalThis.cancelAnimationFrame;
}

// 2b. Paced by the GPU (WebGL2 fences): the delay counts from when the GPU has drawn
// the live frame; the samples are drawn off screen and shown only once the GPU has
// finished them; meanwhile nothing waits for it, no frame is requested, and input
// stops it at once with the scene back exactly.
{
  const frames=[];let now=0;
  globalThis.requestAnimationFrame=fn=>{frames.push(fn);return frames.length;};
  globalThis.cancelAnimationFrame=id=>{if(frames[id-1])frames[id-1]=null;};
  const flush=(max=200)=>{let n=0;while(n<max){const i=frames.findIndex(Boolean);if(i<0)break;const fn=frames[i];frames[i]=null;now+=16;fn(now);n++;}return n;};
  const pending=()=>frames.some(Boolean),wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(45,1.33,.1,500);camera.position.set(30,20,30);camera.lookAt(0,0,0);camera.updateMatrixWorld();
  const box=new THREE.Mesh(new THREE.BoxGeometry(10,4,10),new THREE.MeshStandardMaterial({envMapIntensity:.75}));scene.add(box);
  const sun=new THREE.DirectionalLight(0xffffff,3);sun.castShadow=true;scene.add(sun,sun.target);
  const bounds=new THREE.Box3().setFromObject(box);R.fitShadow(sun,bounds,R.sunDirection(R.solarPosition()),2048);
  // The GPU: a fence signals once the test has the GPU finish what was sent before it.
  let instant=false;const fences=new Map(),deleted=[],renders=[],finish=()=>{for(const f of fences.keys())fences.set(f,true);};
  const gl={SYNC_GPU_COMMANDS_COMPLETE:0x9117,SYNC_STATUS:0x9114,SIGNALED:0x9119,UNSIGNALED:0x9118,
    fenceSync(){const f={};fences.set(f,instant);return f;},flush(){},deleteSync(f){fences.delete(f);deleted.push(f);},isContextLost:()=>false,
    getSyncParameter(f,name){assert.equal(name,0x9114);return fences.get(f)?0x9119:0x9118;}};
  const renderer={getContext:()=>gl,extensions:{has:()=>true},capabilities:{maxTextureSize:4096,maxSamples:4},toneMappingExposure:.85,shadowMap:{autoUpdate:false,needsUpdate:false},
    getDrawingBufferSize:v=>v.set(64,48),setRenderTarget(){},render(target){renders.push(target===scene?'scene':'quad');}};
  const snapshot=()=>JSON.stringify({sun:sun.position.toArray(),cam:[sun.shadow.camera.left,sun.shadow.camera.right],env:box.material.envMapIntensity,children:scene.children.length,view:camera.view?.enabled||false});
  const before=snapshot(),tier=R.realismTier({override:'high'});tier.refine={...tier.refine,samples:4,perFrame:3,seconds:60,delay:0};
  const refiner=R.createRefiner({renderer,scene,camera,sun,bounds,tier:()=>tier});
  const scenes=()=>renders.filter(r=>r==='scene').length;
  // A live frame the GPU is still drawing: the refinement waits for it, then for the delay.
  refiner.schedule();await wait(4*R.REFINE_POLL_MS);
  ok(refiner.state==='waiting'&&scenes()===0&&fences.size===1,'the delay waits for the GPU to draw the live frame: '+refiner.state);
  finish();await wait(3*R.REFINE_POLL_MS);
  assert.equal(refiner.state,'refining','the live frame drawn, the delay passed: it begins');checks++;
  ok(scenes()===2&&fences.size===1,'a base frame and one sample are drawn off screen, and fenced: '+scenes());
  await wait(4*R.REFINE_POLL_MS);
  ok(!pending()&&refiner.inspect().frames===0&&refiner.inspect().samples===0,'while the GPU draws the sample, no frame is requested and nothing is shown');
  // A stray schedule (a key let go) leaves a refinement under way as it is.
  const inFlight=[...fences.keys()][0];refiner.schedule();ok(refiner.state==='refining'&&fences.has(inFlight),'a refinement under way keeps its fence when scheduled again');
  // Input while the GPU is busy: stopped at once, its fence dropped, the scene back exactly.
  refiner.pause();ok(refiner.state==='paused'&&fences.size===0&&deleted.includes(inFlight)&&snapshot()===before&&!pending(),'input stops it at once while the GPU is busy');
  await wait(4*R.REFINE_POLL_MS);ok(!pending()&&refiner.inspect().frames===0,'and nothing is shown after the input');
  // Resumed: shown once the GPU has finished, then quick batches take more samples.
  refiner.schedule();finish();await wait(3*R.REFINE_POLL_MS);
  ok(refiner.state==='refining'&&!pending(),'resumed: the next sample is drawn, not yet shown');
  finish();await wait(3*R.REFINE_POLL_MS);
  ok(pending(),'the GPU done, the image is shown in the next display frame');
  flush(1);let state=refiner.inspect();ok(state.frames===1&&state.samples===2&&state.paced===true,'the kept sample and the new one are shown: '+JSON.stringify(state));
  // A quick GPU (each batch done at once): more samples per batch, up to the tier's.
  instant=true;for(let i=0;i<20&&refiner.state==='refining';i++){await wait(2);flush(1);}
  state=refiner.inspect();ok(refiner.state==='converged'&&state.samples===4&&state.frames<4,'converged with fewer frames than samples (more samples per quick batch): '+JSON.stringify(state));
  ok(snapshot()===before&&fences.size===0&&!pending(),'converged: the scene exactly as it was, no fence left, no frame requested');
  refiner.dispose();
  delete globalThis.requestAnimationFrame;delete globalThis.cancelAnimationFrame;
}

// 3. Planting: deterministic, by area, clear of what is kept clear, within limits.
{
  const garden={id:'front_garden|SITE|green|front_garden|0',rect:[.5,.5,9.5,5.5],y:-.06};
  const one=R.plantGarden(garden),two=R.plantGarden({...garden});
  assert.deepEqual(one,two,'the same garden is planted the same way every load');checks++;
  ok(JSON.stringify(R.plantGarden({...garden,id:'other'}))!==JSON.stringify(one),'another garden, another planting');
  ok(one.palms.length>=1&&one.shrubs.length>=6&&one.cover.length>=40,'a 45 m² garden: palms, shrubs and ground cover: '+[one.palms.length,one.shrubs.length,one.cover.length]);
  const inRect=(p,[x0,z0,x1,z1])=>p.x>=x0&&p.x<=x1&&p.z>=z0&&p.z<=z1;
  ok([...one.palms,...one.shrubs,...one.cover].every(p=>inRect(p,garden.rect)&&p.y===garden.y),'every plant stands on its garden');
  const big=R.plantGarden({id:'big',rect:[0,0,20,20],y:0}),small=R.plantGarden({id:'small',rect:[0,0,6,5],y:0});
  ok(big.cover.length>small.cover.length*6&&big.shrubs.length>small.shrubs.length*3,'density follows the area');
  const bed=R.plantGarden({id:'bed',rect:[9,20.6,11.2,22.4],y:.03});ok(bed.palms.length===0&&bed.shrubs.length>0,'a small courtyard bed gets shrubs, no palm');
  ok(R.plantGarden({id:'strip',rect:[0,0,24,1],y:0}).palms.length===0,'no palm in a strip narrower than 1.6 m');
  // Kept clear: a path across the garden and the building beside it.
  const path=[3,0,4.5,6],house=[9,0,20,6],clear=[path,house];
  const free=(x,z,m)=>clear.every(([a,b,c,d])=>x<a-m||x>c+m||z<b-m||z>d+m);
  const kept=R.plantGarden({id:'kept',rect:[0,0,10,6],y:0},free);
  ok(kept.palms.every(p=>free(p.x,p.z,1.1))&&kept.shrubs.every(s=>free(s.x,s.z,s.size*.75+.1))&&kept.cover.every(c=>free(c.x,c.z,.08)),'nothing on the path or against the building');
  ok(kept.cover.length>0,'the rest of the garden is planted');
  // An irregular lawn: only its own area.
  const L={id:'L',rect:[0,0,10,10],y:0,inside:(x,z)=>x<=4||z<=4};
  ok(Object.values(R.plantGarden(L)).flat().every(p=>p.x<=4||p.z<=4),'an L-shaped lawn is planted inside the L only');
  // Limits across a site, and a very large lawn stays bounded.
  const site=R.plantSite([{id:'a',rect:[0,0,80,80],y:0},{id:'b',rect:[100,0,180,80],y:0}],()=>true,{palms:10,shrubs:50,cover:200});
  ok(site.palms.length===10&&site.shrubs.length===50&&site.cover.length===200,'plantSite keeps the limits');
  const field=R.plantGarden({id:'field',rect:[0,0,300,300],y:0});ok(field.cover.length<12000&&field.cover.length>1000,'a 9 ha lawn is planted on a coarser grid: '+field.cover.length);
  ok(JSON.stringify(R.plantSite([{id:'b',rect:[0,0,5,5],y:0},{id:'a',rect:[10,0,15,5],y:0}]))===JSON.stringify(R.plantSite([{id:'a',rect:[10,0,15,5],y:0},{id:'b',rect:[0,0,5,5],y:0}])),'the order of the gardens does not change the planting');
}

// 4. The plot wall: only with stated gates, open at each, inside the plot.
{
  const plot=[0,0,25,36];
  assert.deepEqual(R.boundaryWall(plot,[]),[],'no stated gate: no wall (a closed wall would mislead)');checks++;
  const gate=R.gateOnPlot(plot,[16.25,0,20.75,.2]);assert.deepEqual(gate,{edge:'N',from:16.25,to:20.75});checks++;
  assert.deepEqual(R.gateOnPlot(plot,[24.8,10,25,12]),{edge:'E',from:10,to:12});checks++;
  const wall=R.boundaryWall(plot,[gate]);
  ok(wall.every(([x0,z0,x1,z1])=>x0>=0&&z0>=0&&x1<=25&&z1<=36&&x1>x0&&z1>z0),'every piece inside the plot');
  ok(!wall.some(([x0,z0,x1,z1])=>z0<.2&&x1>16.25+1e-9&&x0<20.75-1e-9),'the gate is open');
  const length=wall.reduce((n,[x0,z0,x1,z1])=>n+Math.max(x1-x0,z1-z0),0);
  ok(Math.abs(length-(2*25+2*(36-.4)-4.5))<1e-6,'the rest of the plot line is walled: '+length);
  const two=R.boundaryWall(plot,[gate,{edge:'W',from:30,to:34}]);ok(two.length===wall.length+1,'a second gate opens its own edge');
}

// 5. The planting as instanced, presentation-only meshes; a look gives them foliage and bark.
{
  const plants=R.plantGarden({id:'g',rect:[0,0,10,6],y:0}),look=R.createLook({tier:R.realismTier({override:'medium'})});
  const land=R.createLandscape({plants,wall:R.boundaryWall([0,0,25,36],[{edge:'N',from:16,to:20}]),wallBase:-.1,look});
  ok(land.group.userData.presentationOnly&&land.group.children.every(child=>child.userData.presentationOnly&&child.isInstancedMesh),'all presentation, all instanced');
  ok(land.group.children.length<=7,'a handful of draws: '+land.group.children.length);
  assert.deepEqual(land.counts,{palms:plants.palms.length,trees:0,shrubs:plants.shrubs.length,cover:plants.cover.length,wallSegments:5,overlays:0});checks++;
  ok(look.kinds.foliage===3&&look.kinds.bark===1&&look.kinds.plaster===1,'crowns, shrubs and cover are foliage, trunks bark, the wall plaster: '+JSON.stringify(look.kinds));
  ok(land.blobs.userData.acsContactShadow&&land.blobs.count===plants.palms.length+plants.shrubs.length&&!land.blobs.castShadow,'a soft contact shadow under each palm and shrub');
  const matrix=new THREE.Matrix4(),p=new THREE.Vector3();land.group.children[0].getMatrixAt(0,matrix);p.setFromMatrixPosition(matrix);
  ok(p.distanceTo(new THREE.Vector3(plants.palms[0].x,plants.palms[0].y,plants.palms[0].z))<1e-6,'the first trunk stands where it was planted');
  land.dispose();look.dispose();
  // A bed with its stated trees, and the site's details over the ground.
  const bed={id:'planter_north',rect:[16.6,10.05,28.05,13.95],y:-.048,trees:13},planted=R.plantGarden(bed);
  ok(planted.trees.length===13&&planted.palms.length===0,'exactly the 13 trees the site states for the bed, and no palm');
  ok(planted.trees.every(t=>t.x>bed.rect[0]&&t.x<bed.rect[2]&&t.z>bed.rect[1]&&t.z<bed.rect[3]&&t.crown>.4&&t.height>t.crown),'each tree in its bed');
  assert.deepEqual(R.plantGarden({...bed}).trees,planted.trees,'the same trees every load');checks++;
  ok(planted.shrubs.every(s=>planted.trees.every(t=>Math.hypot(t.x-s.x,t.z-s.z)>=.5)),'no shrub against a trunk');
  const look2=R.createLook({tier:R.realismTier({override:'medium'})});
  const site=R.createLandscape({plants:planted,look:look2,overlays:[{kind:'coping',box:[0,0,0,5,.14,.12]},{kind:'soil',box:[.12,0,.12,4.88,.012,3.88]},{kind:'paving',box:[6,0,0,7.2,.01,5]},{kind:'asphalt',box:[8,0,0,11,.006,5]},{kind:'paint',box:[8,.006,0,8.1,.01,5]}]});
  ok(site.counts.trees===13&&site.counts.overlays===5,'trees and details counted');
  ok(look2.kinds.coping===1&&look2.kinds.soil===1&&look2.kinds.paving===1&&look2.kinds.asphalt===1&&look2.kinds.bark===1,'details take their surfaces: '+JSON.stringify(look2.kinds));
  ok(site.group.children.every(child=>child.userData.presentationOnly&&(!child.isInstancedMesh||child.count>0)),'presentation only; nothing empty is drawn');
  site.dispose();look2.dispose();
  const empty=R.createLandscape({plants:{palms:[],shrubs:[],cover:[]}});ok(empty.counts.palms===0&&!empty.group.children.includes(empty.blobs),'nothing planted, nothing drawn');empty.dispose();
}

// 6. The sand: soft variation, the same every load.
{
  const a=R.sandGeometry(500,{centre:[12,18]}),b=R.sandGeometry(500,{centre:[12,18]}),colors=a.attributes.color.array;
  ok(Buffer.from(colors.buffer).equals(Buffer.from(b.attributes.color.array.buffer)),'deterministic');
  let min=Infinity,max=-Infinity;for(let i=0;i<colors.length;i+=3){min=Math.min(min,colors[i]);max=Math.max(max,colors[i]);}
  ok(min>.85&&max<1.15&&max-min>.05,'subtle variation, never a pattern: '+[min.toFixed(3),max.toFixed(3)]);
  a.computeBoundingSphere();ok(Math.abs(a.boundingSphere.radius-500)<1,'it reaches the horizon radius');
}

// 7. A designer's trees and lawns; the flat roof; the compiler's leaves.
{
  const kind=(names,color)=>R.classifyDesignerPart(names,{color:color?new THREE.Color(color):null}).kind;
  for(const [names,expected] of [[['SITE_trees','SITE'],'foliage'],[['palm_tree'],'foliage'],[['tree_trunk'],'bark'],[['أشجار'],'foliage'],[['نخيل'],'foliage'],
    [['L0_TreeCanopy'],'foliage'],[['street'],'asphalt'],[['planter'],'grass'],[['garden'],'grass'],[['plant_room'],null],[['SITE_ground','SITE'],'sand']])assert.equal(kind(names),expected,names.join('/'));
  checks+=11;
  ok(R.classifyDesignerPart(['SITE_trees'],{color:new THREE.Color('#3f7a2c')}).keepColor,'a green tree keeps the designer\'s green');
  ok(!R.classifyDesignerPart(['SITE_trees'],{color:new THREE.Color('#cdbb98')}).keepColor,'a beige tree becomes foliage green');
  ok(R.classifyDesignerPart(['tree_trunk'],{color:new THREE.Color('#6b4a2a')}).keepColor,'a brown trunk keeps its brown');
  assert.equal(R.classifyDesignerPart(['roof','ROOF_roof']).kind,'roof_tiles');assert.equal(R.classifyDesignerPart(['roof'],{industrial:true}).kind,'metal_cladding');
  assert.deepEqual(R.classifyApprovedPart({kind:'FURN',material:'leaf'}),{kind:'foliage',keepColor:true,group:'other'});
  assert.equal(R.classifyApprovedPart({kind:'FLOOR',material:'floor',roofLevel:true}).kind,'roof_tiles');checks+=4;
  const tiles=R.PBR_PRESETS.roof_tiles,{l}=R.hsl(tiles.color);ok(l>.75&&tiles.under,'the roof is light, with a plastered edge');
}

// 8. Glass reflects more along a facade than head-on (Fresnel), on its own program.
{
  const look=R.createLook({tier:R.realismTier({override:'medium'})}),mesh=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial());look.assign(mesh,'glass_tinted');
  const lib=THREE.ShaderLib.physical,shader={uniforms:THREE.UniformsUtils.clone(lib.uniforms),vertexShader:lib.vertexShader,fragmentShader:lib.fragmentShader};
  mesh.material.onBeforeCompile(shader);
  ok(shader.fragmentShader.includes('float acsF=pow(1.0-saturate(abs(dot(normalize(normal),normalize(vViewPosition)))),5.0);')&&shader.fragmentShader.indexOf('acsF')>shader.fragmentShader.indexOf('gl_FragColor = vec4( outgoingLight, diffuseColor.a );'),'the Fresnel term follows three\'s opaque_fragment');
  assert.equal(mesh.material.customProgramCacheKey(),'acs-glass-1');checks++;
  look.dispose();
}

// 9. Walking: a wall stops the step across it and the walker slides along it; water is not walked on.
{
  const wall=new THREE.Box3(new THREE.Vector3(10.375,0,6),new THREE.Vector3(10.625,3.6,14));
  let step=walkStep({x:11,z:8},{x:10.6,z:8.4},[wall]);ok(step.blocked&&step.x===11&&Math.abs(step.z-8.4)<1e-9,'blocked across, sliding along: '+JSON.stringify(step));
  step=walkStep({x:11,z:8},{x:11.2,z:8.2},[wall]);ok(!step.blocked&&step.x===11.2,'free away from it');
  step=walkStep({x:10.5,z:8},{x:10.7,z:8},[wall]);ok(!step.blocked,'a start inside a wall does not hold the walker');
  step=walkStep({x:5,z:5},{x:5.3,z:5},[],.28,(x,z)=>x>5.2);ok(step.blocked&&step.x===5,'water (or any no-go) stops a step');
  // The plot's ground is open over the pool (as the compiler builds it); the floor covers the north wing.
  const plane=(x0,z0,x1,z1)=>({box:new THREE.Box3(new THREE.Vector3(x0,-.15,z0),new THREE.Vector3(x1,-.1,z1))});
  const surfaces=[plane(0,0,25,16),plane(0,20,25,36),plane(0,16,9.5,20),plane(15.5,16,25,20),{box:new THREE.Box3(new THREE.Vector3(3.5,-.3,6),new THREE.Vector3(21.5,0,14))},
    {box:new THREE.Box3(new THREE.Vector3(9.7,-1.7,16.2),new THREE.Vector3(15.3,-.15,19.8)),water:true},{box:new THREE.Box3(new THREE.Vector3(3,3.5,6),new THREE.Vector3(22,3.8,30))}];
  assert.deepEqual(groundUnder(1,1,-.1,surfaces,-.135),{y:-.1,water:false});assert.deepEqual(groundUnder(10,10,-.1,surfaces,-.135),{y:0,water:false},'a 10 cm step up onto the floor');
  assert.equal(groundUnder(12,18,-.1,surfaces,-.135).water,true,'the pool is water');assert.deepEqual(groundUnder(-5,-5,-.1,surfaces,-.135),{y:-.135,water:false},'beyond the plot: the ground');
  assert.equal(groundUnder(10,10,0,surfaces,-.135).y,0,'the roof slab above is not a floor');checks+=5;
  ok(WALK_EYE===1.6,'eye level 1.6 m');
}

// 10. A designer's lawn mesh: its upward faces, by height, each a garden.
{
  const lawn=(x0,y0,z0,x1,y1,z1)=>new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0).toNonIndexed().translate((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
  const {mergeGeometries}=await import('three/addons/utils/BufferGeometryUtils.js');
  const mesh=new THREE.Mesh(mergeGeometries([lawn(0,0,0,4,.05,10),lawn(8,0,0,12,.05,3),lawn(20,.28,20,22,.33,21.4)]));mesh.name='SITE_garden';mesh.updateMatrixWorld();
  const gardens=designerGardens([mesh]);
  ok(gardens.length===2,'two heights, two gardens: '+gardens.map(g=>g.id));
  const low=gardens.find(g=>Math.abs(g.y-.05)<1e-6),high=gardens.find(g=>Math.abs(g.y-.33)<1e-6);
  ok(low&&high&&low.inside(2,5)&&low.inside(10,1)&&!low.inside(6,1)&&!low.inside(10,5),'the planted area is the lawn itself, not its bounding box');
  ok(high.inside(21,20.7)&&!high.inside(19,20.7),'the raised bed');
}

// 11. A ceiling over each storey's floors: over the rooms, not over the courtyard;
//     storeys by name, or by the floors' own heights when the model names none.
{
  const {mergeGeometries}=await import('three/addons/utils/BufferGeometryUtils.js');
  const slab=(x0,y0,z0,x1,y1,z1)=>new THREE.BoxGeometry(x1-x0,y1-y0,z1-z0).toNonIndexed().translate((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
  // A ring of rooms around a 8 x 9 m courtyard, and a first floor over the north wing.
  const ground=new THREE.Mesh(mergeGeometries([slab(-9,0,-12,9,.3,-4),slab(-9,0,5,9,.3,12),slab(-9,0,-4,-4,.3,5),slab(4,0,-4,9,.3,5)]));ground.updateMatrixWorld();
  const first=new THREE.Mesh(slab(-9,3.5,-12,9,3.75,-4));first.updateMatrixWorld();
  const bounds=new THREE.Box3(new THREE.Vector3(-9,0,-12),new THREE.Vector3(9,7,12));
  const named=designerCeilings([ground,first],[{floor:0,box:new THREE.Box3(new THREE.Vector3(-9,0,-12),new THREE.Vector3(9,3.5,12))},{floor:3.5,box:new THREE.Box3(new THREE.Vector3(-9,3.5,-12),new THREE.Vector3(9,6.8,-4))}],bounds);
  ok(named.length===2,'one ceiling per storey: '+named.length);
  const [low,high]=named;
  ok(low.inside(0,-8)&&low.inside(-6,0)&&!low.inside(0,0),'the ground storey\'s ceiling covers its rooms, not the courtyard');
  ok(Math.abs(low.positions[1]-(3.5-.03))<1e-9&&Math.abs(high.positions[1]-(6.8-.03))<1e-9,'each just under its storey\'s top');
  ok(high.inside(0,-8)&&!high.inside(0,8),'the first floor\'s ceiling covers the north wing only');
  const a=new THREE.Vector3(...low.positions.slice(0,3)),b=new THREE.Vector3(...low.positions.slice(3,6)),c=new THREE.Vector3(...low.positions.slice(6,9));
  ok(new THREE.Vector3().subVectors(b,a).cross(new THREE.Vector3().subVectors(c,a)).y<0,'it faces down, into the room');
  const unnamed=designerCeilings([ground,first],[],bounds);
  ok(unnamed.length===2&&Math.abs(unnamed[0].positions[1]-(3.75-.03))<1e-9,'without storey names, the next floor\'s height is the top of the one below');
  ok(designerCeilings([],[],bounds).length===0,'no floors, no ceiling');
}

// 12. The sky image is the right way up for three's equirectangular lookup (v = asin(y)/pi + 0.5,
//     row 0 at v = 0): the last row is the blue zenith, the first the warm ground below.
{
  const w=32,h=16,data=R.skyPixels(w,h,R.sunDirection(R.solarPosition()),{clouds:false}),half=THREE.DataUtils.fromHalfFloat;
  const row=j=>{let r=0,g=0,b=0;for(let i=0;i<w;i++){const o=(j*w+i)*4;r+=half(data[o]);g+=half(data[o+1]);b+=half(data[o+2]);}return [r/w,g/w,b/w];};
  const top=row(h-1),bottom=row(0);
  ok(top[2]>top[0]*2,'the top row is the blue sky overhead: '+top.map(v=>v.toFixed(2)));
  ok(bottom[0]>bottom[2],'the bottom row is the ground below: '+bottom.map(v=>v.toFixed(2)));
  const up=new THREE.Vector3(0,1,0),uv=Math.asin(up.y)/Math.PI+.5;ok(Math.abs(uv*h-(h-.5))<.6,'three looks up at the last row');
}

// 13. A tap walks to the floor tapped; by a wall it stops about 1.2 m short of it, never
//     with the nose on it (owner villa run 4: the camera ended 0.3 m from a blank wall).
{
  const wall=new THREE.Box3(new THREE.Vector3(10,0,-5),new THREE.Vector3(10.2,3,5)),from={x:0,z:0};
  ok(Math.abs(boxAhead(0,0,1,0,[wall])-10)<1e-9,'the wall face 10 m ahead');
  ok(boxAhead(0,0,-1,0,[wall])===Infinity&&boxAhead(0,0,0,1,[wall],7)===7,'none behind or beside: `far`');
  ok(boxAhead(10.1,0,1,0,[wall])===Infinity,'a box the walker stands in does not count');
  ok(Math.abs(boxAhead(0,0,.8,.6,[wall,new THREE.Box3(new THREE.Vector3(0,0,6),new THREE.Vector3(30,3,6.2))])-10)<1e-9,'on a slant: the distance along the way to the nearer wall');
  const near=stopShort(from,{x:9.6,z:0},boxAhead(0,0,1,0,[wall],9.6+WALL_GAP));
  ok(WALL_GAP===1.2&&Math.abs(near.x-(10-WALL_GAP))<1e-9&&near.z===0,'a tap 0.4 m before the wall stops 1.2 m before it: '+JSON.stringify(near));
  const open=stopShort(from,{x:6,z:0},boxAhead(0,0,1,0,[wall],6+WALL_GAP));
  ok(open.x===6&&open.z===0,'open floor: the point itself (the wall 4 m beyond it)');
  const behind=stopShort(from,{x:14,z:0},boxAhead(0,0,1,0,[wall],14+WALL_GAP));
  ok(behind.x===14,'a point behind the wall keeps its way (the walls stop the walker, as before)');
  const close=stopShort({x:9,z:0},{x:9.7,z:0},boxAhead(9,0,1,0,[wall],.7+WALL_GAP));
  ok(close.x===9,'already within 1.2 m: no step towards the wall');
}

// 14. The walk's advice is for the device: the pad and a tap on a phone, the keys on a computer.
{
  const phone=walkAdvice(true).join(' · '),desk=walkAdvice(false).join(' · ');
  ok(phone.includes('الدائرة')&&phone.includes('المس الأرض')&&!/WASD|الحاسب|الأسهم/.test(phone),'a phone: the pad and a tap only: '+phone);
  ok(desk.includes('WASD')&&desk.includes('الأسهم')&&!desk.includes('الدائرة'),'a computer: the keys: '+desk);
  ok(walkAdvice(true).every(text=>text.length<=45)&&walkAdvice(false).every(text=>text.length<=45),'short phrases');
}

// 15. Launch test round 3 (L3-9): a walker stopped by a wall stood with the eye 28 cm from it
//     and saw one colour. The eye stays a step (0.6 m) back from what it faces: a step that
//     would bring it nearer is not taken, or slides along the wall; a doorway straight ahead
//     is walked through; looking along a wall, or walking away, is free; a walker already
//     nearer is only kept from going nearer. The visitor's walk has the same rule (its twin).
{
  const wall=new THREE.Box3(new THREE.Vector3(-5,0,-10.2),new THREE.Vector3(5,3,-10));   // its face 10 m ahead (yaw 0 looks along -z)
  const door=[new THREE.Box3(new THREE.Vector3(-5,0,-10.2),new THREE.Vector3(-.45,3,-10)),new THREE.Box3(new THREE.Vector3(.45,0,-10.2),new THREE.Vector3(5,3,-10))];
  const approved=boxes=>(feet,dx,dz,far)=>boxAhead(feet.x,feet.z,dx,dz,boxes,far);
  const both=(from,to,yaw,boxes)=>{const a=keepSight({...from,y:0},to,yaw,approved(boxes)),g=guestKeepSight(from,to,yaw,boxes);
    ok(Math.abs(a.x-g.x)<1e-12&&Math.abs(a.z-g.z)<1e-12&&a.blocked===g.blocked,'the visitor\'s walk keeps the same sight: '+JSON.stringify([a,g]));return a;};
  ok(WALK_SIGHT===.6&&GUEST_WALK_SIGHT===WALK_SIGHT,'a step back: 0.6 m in both walks');
  let at=both({x:0,z:-9.3},{x:0,z:-9.4},0,[wall]);
  ok(at.z===-9.4&&!at.blocked,'up to 0.6 m from the wall: walked '+JSON.stringify(at));
  at=both({x:0,z:-9.35},{x:0,z:-9.45},0,[wall]);
  ok(at.z===-9.35&&at.x===0&&at.blocked,'nearer than 0.6 m: the step is not taken '+JSON.stringify(at));
  at=both({x:0,z:-9.35},{x:.1,z:-9.45},0,[wall]);
  ok(at.x===.1&&at.z===-9.35&&at.blocked,'a slanting step slides along the wall '+JSON.stringify(at));
  at=both({x:0,z:-9.35},{x:0,z:-9.45},0,door);
  ok(at.z===-9.45&&!at.blocked,'a doorway straight ahead is walked through '+JSON.stringify(at));
  at=both({x:0,z:-9.7},{x:-.1,z:-9.7},Math.PI/2,[wall]);
  ok(at.x===-.1&&!at.blocked,'looking along the wall, the walker walks on beside it '+JSON.stringify(at));
  at=both({x:0,z:-9.5},{x:0,z:-9.4},0,[wall]);
  ok(at.z===-9.4&&!at.blocked,'a walker nearer than 0.6 m walks back from the wall '+JSON.stringify(at));
  at=both({x:0,z:-9.7},{x:0,z:-9.75},0,[wall]);
  ok(at.z===-9.7&&at.blocked,'and is kept from going nearer '+JSON.stringify(at));
  at=both({x:0,z:-9.7},{x:.1,z:-9.7},0,[wall]);
  ok(at.x===.1&&!at.blocked,'but walks sideways along it '+JSON.stringify(at));
}

// 16. The room's own light (owner's walk, 2026-12-08: a blue, glossy living-room floor, its
//     walls blue grey). Inside a storey a view is lit by it, not by the open sky's image
//     light (which viewLight in ui/walk-rules.mjs decides, test_room_light.mjs): neutral where
//     the sky is blue, most from the ceiling and least from the floor, never brighter than
//     the sky's horizon (nothing indoors washes out white, V-105), and kept whole in a
//     refined frame, where the open sky's image light is kept in part.
{
  const at=y=>new THREE.Vector3(Math.sqrt(Math.max(0,1-y*y)),y,0);
  const up=R.roomRadiance(at(1)),side=R.roomRadiance(at(0)),down=R.roomRadiance(at(-1));
  ok([up,side,down].every(c=>c.every(Number.isFinite)&&c[0]===c[1]&&c[1]===c[2]),'the room light is neutral: '+JSON.stringify([up,side,down]));
  ok(up[0]>side[0]&&side[0]>down[0]&&down[0]>0,'most from the ceiling, least from the floor');
  let last=Infinity,steady=true;for(let y=1;y>=-1.0001;y-=.05){const v=R.roomRadiance(at(Math.max(-1,y)))[0];if(v>last+1e-12)steady=false;last=v;}
  ok(steady,'and evenly between, without a band');
  const sun=R.sunDirection(R.solarPosition()),zenith=R.skyRadiance(at(1),sun),horizon=R.skyRadiance(new THREE.Vector3(1,.01,0).normalize(),sun);
  ok(zenith[2]>zenith[0]*2&&Math.max(...up)<=Math.min(...horizon),'where the sky above is blue; never brighter than the sky at the horizon: '+JSON.stringify({up,horizon}));
  // Refined: the room light kept whole, the open sky's in part (leaves keep more), both put back exactly.
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(60,.5,.05,500);camera.position.set(5,1.6,15);camera.lookAt(4,1,21);camera.updateMatrixWorld();
  const wall=new THREE.Mesh(new THREE.BoxGeometry(6,3,.2),new THREE.MeshStandardMaterial({envMapIntensity:.9})),leaf=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),new THREE.MeshStandardMaterial({envMapIntensity:.8}));
  leaf.material.userData.acsSkyKeep=.85;scene.add(wall,leaf);
  const sunLight=new THREE.DirectionalLight(0xffffff,3);sunLight.castShadow=true;scene.add(sunLight,sunLight.target);
  const bounds=new THREE.Box3().setFromObject(wall);R.fitShadow(sunLight,bounds,sun,1024);
  const renderer={extensions:{has:()=>true},capabilities:{maxTextureSize:4096,maxSamples:4},toneMappingExposure:.85,shadowMap:{autoUpdate:false,needsUpdate:false},
    getDrawingBufferSize:v=>v.set(64,48),setRenderTarget(){},render(){}};
  const acc=R.createAccumulator({renderer,scene,camera,sun:sunLight,bounds,lights:[]});
  scene.environment=new THREE.Texture();
  acc.begin();
  ok(Math.abs(wall.material.envMapIntensity-.9*R.SKY_KEEP)<1e-12&&Math.abs(leaf.material.envMapIntensity-.8*.85)<1e-12,'outside, a refined frame keeps the open sky\'s image light in part');
  acc.end();ok(wall.material.envMapIntensity===.9&&leaf.material.envMapIntensity===.8,'and puts it back');
  const room=new THREE.Texture();room.userData.acsRoomLight=true;room.userData.acsSkyKeep=1;scene.environment=room;
  acc.begin();
  ok(wall.material.envMapIntensity===.9&&leaf.material.envMapIntensity===.8,'inside, it keeps the room light whole (it would go dark and blue otherwise)');
  acc.end();ok(wall.material.envMapIntensity===.9&&leaf.material.envMapIntensity===.8&&scene.environment===room,'and puts the scene back as it was');
  // Owner's iPhone, 2026-12-16 (IMG_1157): the view resized while a refinement ran (the
  // toolbar folding as the page scrolls) and the next live frame came out stretched,
  // because ending the refinement put back the camera's shape from before the resize.
  // A sample leaves the camera as it found it, and ending keeps the shape it has now.
  acc.size(64,48);acc.begin();
  acc.sample();ok(camera.aspect===.5&&!camera.view?.enabled,'a sample leaves the camera\'s shape and view as they were');
  camera.aspect=.8;camera.updateProjectionMatrix();const resized=camera.projectionMatrix.elements.slice();
  acc.sample();ok(camera.aspect===.8,'a resize between samples is kept by the next sample');
  acc.end();ok(camera.aspect===.8&&camera.projectionMatrix.elements.every((v,i)=>Math.abs(v-resized[i])<1e-12),'ending the refinement keeps the view\'s new shape: '+camera.aspect);
  acc.dispose();
}

console.log('NAVIGABLE REALISM: '+checks+' passed; refinement budgets and life cycle, planting, plot wall, landscape meshes, sand, trees and roof, Fresnel glass, walking, a tap stopping short of a wall, the walk advice per device, the eye a step back from a wall, the room\'s own light inside.');
