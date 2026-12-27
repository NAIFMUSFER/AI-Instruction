/* «أدوات المقطع»: the building cut open along its width, height or depth.

   One set of three planes cuts the whole picture: the model, the furniture shown in it, its
   façades, roof, door frames, and the plot and street beside it. Only the model used to be cut,
   by whoever remembered its materials, so the furniture, the glass and the roof stood whole in
   front of the cut (audit 2026-12-25). sync() gives the planes to every part the scene holds,
   whenever it came (the furniture arrives after the model); the studio names what stays whole:
   the ground under the plot, the marks the user drew, his own camera. */
import * as THREE from 'three';

const FAR=1e6,AXES=['x','y','z'];
const materialsOf=object=>object.isMesh?[].concat(object.material||[]).filter(m=>!m.isShaderMaterial):[];

/** Whether a picked point lies on the part that is cut away, so nothing unseen answers a tap. */
export const cutAway=hit=>materialsOf(hit.object).some(m=>(m.clippingPlanes||[]).some(plane=>plane.distanceToPoint(hit.point)<0));

/** scene; whole(): the scene's children the cut leaves whole; built(): the building's own box
    (render/frame-bounds.mjs builtBox), or null;
    changed(): the picture must be drawn again (it calls sync); say(text): the status line. */
export function createSectionCut({scene,whole,built,changed,say,byId=id=>document.getElementById(id)}){
  // a plane keeps what lies before it
  const planes=[[-1,0,0],[0,-1,0],[0,0,-1]].map(way=>new THREE.Plane(new THREE.Vector3(...way),FAR));
  const on=()=>planes.some(plane=>plane.constant<FAR);
  const label=(axis,text)=>{const el=byId('clipVal_'+axis);if(el)el.textContent=text;};
  let dressed=false;
  function sync(){
    const cut=on();if(!cut&&!dressed)return;
    dressed=cut;const kept=new Set(whole()),want=cut?planes:null;
    for(const child of scene.children)if(!kept.has(child))child.traverse(object=>{
      for(const m of materialsOf(object))if((m.clippingPlanes||null)!==want){m.clippingPlanes=want;m.clipShadows=cut;m.needsUpdate=true;}
    });
  }
  // percent of the way across the building itself, its height from its lowest floor to its roof (a
  // sphere round a wide, low building emptied the picture over half the way); the far end cuts
  // nothing, not the garden beyond the building
  function set(axis,percent){
    const i=AXES.indexOf(axis),box=built();if(!box)return;
    const from=axis==='y'?box.floor:box.min.getComponent(i),at=from+(box.max.getComponent(i)-from)*percent/100,cut=percent<100;
    planes[i].constant=cut?at:FAR;label(axis,cut?at.toFixed(1)+' م':'—');changed();
  }
  function reset(){
    if(!on())return;
    AXES.forEach((axis,i)=>{planes[i].constant=FAR;label(axis,'—');const slider=byId('clip_'+axis);if(slider)slider.value=100;});
    changed();
  }
  for(const axis of AXES){const slider=byId('clip_'+axis);if(slider)slider.oninput=()=>set(axis,+slider.value);}
  const cancel=()=>{reset();say('أُلغي المقطع.');};
  if(byId('clipReset'))byId('clipReset').onclick=cancel;
  return {set,reset,cancel,sync,on};
}
