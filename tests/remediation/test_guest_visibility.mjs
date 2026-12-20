// Opening engineering details or the presentation board must not keep
// rotating the obscured building, even on low frame rate devices.
import assert from 'node:assert/strict';
import {guestRenderLoop} from '../../public/app/render/guest-presentation.mjs';

const callbacks=new Map(),observations=[],panel={},body={classList:{contains:v=>v==='acs-entered'}};
const active=new Set();
let id=0;
const root={classList:{contains:name=>active.has(name)}};
const document={body,documentElement:root,hidden:false,getElementById:name=>name==='acsWorkspace'?panel:null,
  querySelector:s=>s.split(',').find(item=>active.has(item.trim()))||null};
class MutationObserver{
  constructor(sync){this.sync=sync;}
  observe(host,options){observations.push({host,...options,sync:this.sync});}
}
const orbit={dampingFactor:.08,autoRotate:true},host={ACS:{guest:true}};
const engine={xr:false,presenting(){return this.xr;},setLoop(fn){this.loop=fn;},frameNumber:()=>painted};
let painted=0,resets=0;
const paint=()=>{painted++;};
const loop=guestRenderLoop({
  document,host,orbit,engine,paint,moving:()=>false,reset:()=>{resets++;},
  schedule:fn=>{callbacks.set(++id,fn);return id;},cancel:i=>callbacks.delete(i)
});
const {stats,request}=loop;
loop.observe(MutationObserver,()=>loop.sync());
loop.sync();
const tick=()=>{const frame=[...callbacks.values()];callbacks.clear();for(const fn of frame)fn();};
assert.equal(stats().owner,'guest');tick();
assert.equal(stats().draws,1);
const changed=selector=>{
  const target=selector==='acs-landing'?root:selector==='#acsWorkspace.on'?panel:null;
  const observer=observations.find(o=>target?o.host===target&&o.attributeFilter.includes('class'):
    o.host===body&&o.subtree&&o.attributeFilter.includes('open'));
  assert.ok(observer);observer.sync();
};
for(const cover of ['acs-landing','#acsWorkspace.on','#acsPresentationBoard[open]','#guestPlanDialog[open]']){
  const shown=stats().draws;
  active.add(cover);changed(cover);
  assert.equal(stats().owner,'hidden');
  assert.equal(callbacks.size,0);
  for(let i=0;i<30;i++){request();tick();}
  assert.equal(stats().draws,shown);assert.equal(stats().pending,false);
  assert.equal(painted,shown);
  active.delete(cover);changed(cover);tick();
  assert.equal(stats().owner,'guest');assert.equal(stats().draws,shown+1);
  assert.equal(stats().pending,true,'previous rotation resumes on return');
}
orbit.autoRotate=false;tick();tick();
assert.equal(stats().pending,false,'static view can rest');
assert.equal(resets,9,'each ownership change resets motion once');
for(const [suspended,lost] of [[true,false],[false,true]]){
  loop.sync(suspended,lost);assert.equal(stats().owner,'hidden');
  request();assert.equal(callbacks.size,0);
  loop.sync();assert.equal(stats().owner,'guest');tick();
}
document.hidden=true;loop.sync();assert.equal(stats().owner,'hidden');
document.hidden=false;engine.xr=true;loop.sync();
assert.equal(stats().owner,'guest-xr');assert.equal(engine.loop,paint);
request();assert.equal(callbacks.size,0);
engine.xr=false;host.ACS.guest=false;loop.sync();
assert.equal(stats().owner,'legacy');assert.equal(engine.loop,paint);
host.ACS.guest=true;loop.sync();assert.equal(engine.loop,null);
assert.equal(stats().owner,'guest');tick();assert.equal(painted,stats().draws);
console.log('PASS landing, engineering, board and plan suppress covered renders and restart on close');
