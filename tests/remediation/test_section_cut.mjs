// «أدوات المقطع» in the studio (ui/section-cut.mjs): one cut for the whole picture.
//
// Audit 2026-12-25: the cut reached only the materials the model's compiler remembered, so the
// furniture, the glass, the façade pieces and the roof covering stood whole in front of it, and
// it passed on to the next building. Here a small scene with one mesh per layer is cut; the test
// in a browser (test_viewer_layers_browser.cjs) does the same on the page.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {createSectionCut,cutAway} from '../../public/app/ui/section-cut.mjs';

const el=()=>({value:'100',textContent:'—',oninput:null,onclick:null});
const page=()=>{const all=Object.fromEntries(['clip_x','clip_y','clip_z','clipVal_x','clipVal_y','clipVal_z','clipReset'].map(id=>[id,el()]));return {all,byId:id=>all[id]||null};};
const box=(name,material=new THREE.MeshStandardMaterial(),x=0)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(1,1,1),material);mesh.name=name;mesh.position.x=x;return mesh;};
function studio(){
  const scene=new THREE.Scene(),model=new THREE.Group(),furniture=new THREE.Group(),storey=new THREE.Group();
  model.add(box('WALL|F0|a|w0'),box('WALL|F0|b|w0'));furniture.add(storey);storey.add(box('chair',[new THREE.MeshStandardMaterial(),new THREE.MeshStandardMaterial()]));
  const ground=box('GROUND_PLANE'),sky=box('SKY',new THREE.ShaderMaterial()),street=box('street');
  scene.add(model,furniture,ground,sky,street);
  const {all,byId}=page(),said=[];let drawn=0,cut;
  cut=createSectionCut({scene,whole:()=>[ground],bounds:{c:new THREE.Vector3(10,2,8),r:10},changed:()=>{drawn++;cut.sync();},say:text=>said.push(text),byId});
  const planesOf=object=>[].concat(object.material).map(m=>m.clippingPlanes||[]);
  return {scene,model,storey,ground,sky,street,all,said,cut,planesOf,drawn:()=>drawn};
}

// the slider cuts everything of the picture, the ground and the sky stay whole
{
  const s=studio();
  s.all.clip_x.value='50';s.all.clip_x.oninput();
  assert.equal(s.drawn(),1,'the picture is drawn again');
  assert.equal(s.all.clipVal_x.textContent,'10.0 م');
  const parts=[...s.model.children,...s.storey.children,s.street];
  for(const part of parts)for(const planes of s.planesOf(part)){
    assert.equal(planes.length,3,part.name+' is cut');
    assert.ok(planes.some(p=>p.distanceToPoint(new THREE.Vector3(11,2,8))<0),part.name+': what lies past the cut goes');
    assert.ok(planes.every(p=>p.distanceToPoint(new THREE.Vector3(9,200,-300))>=0),part.name+': only the moved axis cuts');
  }
  assert.ok(parts.every(part=>[].concat(part.material).every(m=>m.clipShadows===true)),'and its shadow with it');
  for(const whole of [s.ground,s.sky])for(const planes of s.planesOf(whole))assert.equal(planes.length,0,whole.name+' stays whole');
  // furniture that arrives after the cut, and a wall painted after it
  const late=box('sofa');s.storey.add(late);s.cut.sync();
  assert.equal(late.material.clippingPlanes,s.model.children[0].material.clippingPlanes,'a part that arrives later takes the same planes');
  // a tap finds nothing on the part that is gone
  const hit=x=>({object:s.model.children[0],point:new THREE.Vector3(x,1,1)});
  assert.equal(cutAway(hit(11)),true);assert.equal(cutAway(hit(9)),false);
  // the far end of a slider cuts nothing, so the garden beyond the model is not lost
  s.all.clip_y.value='100';s.all.clip_y.oninput();
  assert.equal(s.all.clipVal_y.textContent,'—');
  assert.equal(cutAway({object:s.model.children[0],point:new THREE.Vector3(9,500,1)}),false);
  // taken off: sliders, labels, materials
  s.all.clipReset.onclick();
  assert.deepEqual(s.said,['أُلغي المقطع.']);
  assert.equal(Number(s.all.clip_x.value),100);assert.equal(s.all.clipVal_x.textContent,'—');
  assert.ok([...parts,late].every(part=>s.planesOf(part).every(planes=>planes.length===0)),'nothing stays cut');
  const drawn=s.drawn();s.cut.reset();assert.equal(s.drawn(),drawn,'a reset with no cut draws nothing again');
}

console.log('PASS section cut: every layer, late parts, taps, reset');
