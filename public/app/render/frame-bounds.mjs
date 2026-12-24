import * as THREE from 'three';

// A walk needs a very short near plane. Across a large yard that same
// projection can round paths, bay lines and the plot to one depth. Keep
// the extra precision for this draw only, including low-end devices
// without the AO pass. Moving inside the file restores the original lens.
export function drawAtScale(camera,bounds,draw){
  const before=camera.near;
  const next=Math.max(before,Math.min(4,bounds.distanceToPoint(camera.position)*.02));
  if(!Number.isFinite(next)||next===before)return draw();
  camera.near=next;camera.updateProjectionMatrix();
  try{return draw();}
  finally{camera.near=before;camera.updateProjectionMatrix();}
}

// The same for a view that rests and is drawn again as it is (the studio's soft light): the near plane
// follows the camera out of the building and comes back with it. bounds: a sphere, {c, r}.
export function nearFollows(camera,bounds){
  const kept=camera.userData.nearKept,base=kept&&kept.set===camera.near?kept.base:camera.near;
  const away=camera.position.distanceTo(bounds.c)-bounds.r,next=away>0?Math.max(base,Math.min(4,away*.03)):base;
  if(!Number.isFinite(next)||next===camera.near)return;
  camera.near=next;camera.userData.nearKept={base,set:next};camera.updateProjectionMatrix();
}

export function frameBounds(box,direction,fov,aspect,margin=1.12,target=null){
  const center=target?target.clone():box.getCenter(new THREE.Vector3()),forward=direction.clone().normalize();
  const right=new THREE.Vector3(0,1,0).cross(forward).normalize(),up=forward.clone().cross(right).normalize();
  const tanV=Math.tan(THREE.MathUtils.degToRad(fov/2)),tanH=tanV*Math.max(aspect,.1);
  let distance=.1;
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const point=new THREE.Vector3(x,y,z).sub(center),depth=point.dot(forward);
    distance=Math.max(distance,Math.abs(point.dot(right))*margin/tanH+depth,Math.abs(point.dot(up))*margin/tanV+depth);
  }
  return {position:center.clone().addScaledVector(forward,distance),target:center};
}
