// Execute the shipped controller handlers without requiring a physical headset.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import fs from 'node:fs';
import * as THREE from 'three';

const source=fs.readFileSync('public/app/ui/workspace-ui-wiring.js','utf8');
const controls=source.slice(source.indexOf('function camWorld()'),source.indexOf('function arScale()'));
const player=new THREE.Group(),head=new THREE.Object3D();
player.position.set(4,0,10);player.add(head);head.position.set(.2,1.64,.3);
const vr={on:true,mode:'vr',snap:true,turnCool:0};
const inputSources=['left','right'].map(handedness=>({handedness,gamepad:{
  axes:[0,0,1,-1],buttons:Array.from({length:6},()=>({pressed:true}))
}}));
const renderer={xr:{isPresenting:true,getCamera:()=>head,getSession:()=>({inputSources})}};
const context=vm.createContext({THREE,vr,renderer,player,model:{}});
vm.runInContext(controls,context);
const start=context.camWorld();
for(const snap of [true,false]){
  vr.snap=snap;
  for(const delta of [.01,.1,30,NaN]){
    context.vrStep(delta);context.vrTeleport();
    assert.ok(start.distanceTo(context.camWorld())<1e-6,'rotation about the viewer preserves eye position');
  }
}
assert.ok(Math.abs(player.rotation.y)>0);
vr.mode='ar';vr.maq=new THREE.Object3D();
context.vrTeleport();
assert.ok(vr.maq.position.length()>0);
context.vrStep(.02);
assert.ok(vr.maq.scale.x>1);
assert.ok(start.distanceTo(context.camWorld())<1e-6);
console.log('PASS headset eye stays fixed under both controllers, floor buttons and trigger. AR model still moves.');
