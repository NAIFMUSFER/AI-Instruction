/* Synthetic designer-style models for the realism tests and screenshots.
   Loaded into a test page as a classic script (window.ACSRealismModels).
   Parts and materials are named the way the ACS Designer names them
   (L0_wall_ext, ROOF_parapet, SITE_pool, ...), with the flat colours a designer
   model carries, so the viewer's surface classification is exercised on
   realistic input. No provider output and no owner data.
   Usage in a page: ACSRealismModels.villaScene(THREE, mergeGeometries). */
(function(){
'use strict';
function builder(THREE,scene){
  const materials=new Map();
  const mat=(name,color,opacity)=>{
    if(!materials.has(name)){
      const m=new THREE.MeshStandardMaterial({color,roughness:.8,metalness:0});
      m.name=name;if(opacity<1){m.transparent=true;m.opacity=opacity;}
      materials.set(name,m);
    }
    return materials.get(name);
  };
  // Boxes are merged per storey part and material into one mesh with positions
  // only (no normals, no UVs), the way the designer's trimesh export arrives.
  const parts=new Map();
  const box=(storey,part,material,x0,y0,z0,x1,y1,z1)=>{
    const w=x1-x0,h=y1-y0,d=z1-z0;if(!(w>0&&h>0&&d>0))return;
    const geometry=new THREE.BoxGeometry(w,h,d).toNonIndexed();geometry.deleteAttribute('normal');geometry.deleteAttribute('uv');
    geometry.translate((x0+x1)/2,(y0+y1)/2,(z0+z1)/2);
    const key=storey+'|'+part+'|'+material.name;if(!parts.has(key))parts.set(key,{storey,part,material,geometries:[]});parts.get(key).geometries.push(geometry);
  };
  function finish(merge){
    const groups=new Map();
    for(const {storey,part,material,geometries} of parts.values()){
      if(!groups.has(storey)){const g=new THREE.Group();g.name=storey;scene.add(g);groups.set(storey,g);}
      const mesh=new THREE.Mesh(merge(geometries),material);mesh.name=storey+'_'+part;groups.get(storey).add(mesh);
      geometries.forEach(g=>g.dispose());
    }
    return scene;
  }
  // A straight wall along x (axis 'x') or z with openings [{at,width,sill,head,glass}].
  function wall(storey,part,material,axis,fixed,from,to,y0,y1,t,openings=[],glass=null,door=null){
    const along=(a,b,lo,hi)=>axis==='x'?box(storey,part,material,a,lo,fixed-t/2,b,hi,fixed+t/2):box(storey,part,material,fixed-t/2,lo,a,fixed+t/2,hi,b);
    const cuts=openings.map(o=>({...o,a:o.at-o.width/2,b:o.at+o.width/2})).sort((p,q)=>p.a-q.a);
    let cursor=from;
    for(const o of cuts){
      along(cursor,o.a,y0,y1);
      along(o.a,o.b,y0,y0+o.sill);along(o.a,o.b,y0+o.head,y1);
      const pane=o.door?door:glass;
      if(pane){
        const lo=y0+o.sill,hi=y0+o.head,thin=o.door?.06:.03;
        const name=o.door?(pane.name==='door'?'door':pane.name):'glass';
        if(axis==='x')box(storey,name,pane,o.a,lo,fixed-thin,o.b,hi,fixed+thin);
        else box(storey,name,pane,fixed-thin,lo,o.a,fixed+thin,hi,o.b);
      }
      cursor=o.b;
    }
    along(cursor,to,y0,y1);
  }
  const camera=(name,position,target)=>{const c=new THREE.PerspectiveCamera(60,1.5,.1,800);c.name=name;c.position.set(...position);c.lookAt(new THREE.Vector3(...target));scene.add(c);};
  return {mat,box,wall,camera,finish};
}

// A courtyard villa on a 25 x 36 m plot, the street to the north (-z): two wings
// around a central courtyard with a pool, a first floor on the north wing, a flat
// roof with parapets, gardens, a timber deck, a driveway and a boundary wall.
function villaScene(THREE,merge){
  const scene=new THREE.Scene(),{mat,box,wall,camera,finish}=builder(THREE,scene);
  const M={
    ground:mat('ground',0xd8ceb6),paving:mat('paving',0xcfc8b8),grass:mat('garden',0xa9c79a),deck:mat('deck',0xc8a77a),
    pool:mat('pool',0x8fc3e6),fence:mat('boundary_wall',0xbcb7ae),gate:mat('gate',0x3b4148),slab:mat('slab',0xbdb8ae),
    ext:mat('wall_ext',0xd6d2ca),int:mat('wall_int',0xece8e0),glass:mat('glass',0x78b2db,.45),door:mat('door',0x6b4a2e),
    roof:mat('roof',0xcfcac0),parapet:mat('parapet',0xd6d2ca),stair:mat('stair',0xc9c3b8)};
  // Plot and boundary wall with a car gate and a door on the street side.
  box('SITE','ground',M.ground,-12.5,-.1,-18,12.5,0,18);
  const fence=(axis,fixed,from,to,gaps=[])=>wall('SITE','boundary_wall',M.fence,axis,fixed,from,to,0,2.4,.25,gaps.map(g=>({...g,sill:0,head:2.4})));
  fence('x',-17.9,-12.5,12.5,[{at:6,width:4.5},{at:-1,width:1.4}]);fence('x',17.9,-12.5,12.5);fence('z',-12.4,-17.8,17.8);fence('z',12.4,-17.8,17.8);
  box('SITE','gate',M.gate,3.75,0,-18,8.25,2.1,-17.85);box('SITE','gate',M.gate,-1.7,0,-18,-.3,2.2,-17.85);
  box('SITE','paving',M.paving,2.5,0,-17.7,9.5,.04,-12.2);box('SITE','paving',M.paving,-2,0,-17.7,0,.04,-12.2);
  box('SITE','garden',M.grass,-12.2,0,-17.7,-2.5,.05,-12.6);box('SITE','garden',M.grass,9.6,0,-12,12.2,.05,12);
  box('SITE','garden',M.grass,-12.2,0,13,-1,.05,17.7);box('SITE','deck',M.deck,0,0,12.6,9,.12,17.7);
  // Ground floor: a ring of rooms (x -9..9, z -12..12) around the courtyard (x -4..4, z -4..5).
  const F0=.3,H0=3.5;
  box('L0','slab',M.slab,-9,0,-12,9,F0,-4);box('L0','slab',M.slab,-9,0,5,9,F0,12);box('L0','slab',M.slab,-9,0,-4,-4,F0,5);box('L0','slab',M.slab,4,0,-4,9,F0,5);
  const win=(at,width=1.6)=>({at,width,sill:.9,head:2.4}),slide=(at,width=3)=>({at,width,sill:0,head:2.6}),entry=at=>({at,width:1.4,sill:0,head:2.5,door:true});
  wall('L0','wall_ext',M.ext,'x',-12,-9,9,F0,H0,.25,[win(-6),entry(-1),win(3),win(6.5)],M.glass,M.door);
  wall('L0','wall_ext',M.ext,'x',12,-9,9,F0,H0,.25,[win(-6),slide(0,4),win(6)],M.glass,M.door);
  wall('L0','wall_ext',M.ext,'z',-9,-12,12,F0,H0,.25,[win(-8),win(-1),win(8)],M.glass);
  wall('L0','wall_ext',M.ext,'z',9,-12,12,F0,H0,.25,[win(-8),win(1),win(8)],M.glass);
  // Courtyard walls are mostly glass: sliding doors onto the pool.
  wall('L0','wall_ext',M.ext,'x',-4,-4,4,F0,H0,.2,[slide(-1.5,3.4),slide(2.4,1.8)],M.glass);
  wall('L0','wall_ext',M.ext,'x',5,-4,4,F0,H0,.2,[slide(0,4.5)],M.glass);
  wall('L0','wall_ext',M.ext,'z',-4,-4,5,F0,H0,.2,[slide(.5,4)],M.glass);
  wall('L0','wall_ext',M.ext,'z',4,-4,5,F0,H0,.2,[slide(.5,4)],M.glass);
  for(const x of [-4,4])wall('L0','wall_int',M.int,'z',x,-12,-4,F0,H0,.12,[{at:-8,width:1,sill:0,head:2.2}]);
  for(const x of [-4,4])wall('L0','wall_int',M.int,'z',x,5,12,F0,H0,.12,[{at:8.5,width:1,sill:0,head:2.2}]);
  for(let s=0;s<10;s++)box('L0','stair',M.stair,6.2,F0+s*.32,-11.6+s*.28,8.6,F0+(s+1)*.32,-11.6+(s+1)*.28+.02);
  // The courtyard: paving, a 6 x 4 m pool in the middle and two planted beds.
  box('SITE','paving',M.paving,-4,0,-4,4,F0-.02,5);
  box('SITE','pool',M.pool,-3,0,-1.5,3,F0-.12,2.5);
  box('SITE','garden',M.grass,-3.6,F0-.02,3.2,-1.6,F0+.03,4.6);box('SITE','garden',M.grass,1.6,F0-.02,3.2,3.6,F0+.03,4.6);
  // First floor on the north wing.
  const F1=H0,H1=H0+3.3;
  box('L1','slab',M.slab,-9,F1,-12,9,F1+.25,-4);
  wall('L1','wall_ext',M.ext,'x',-12,-9,9,F1+.25,H1,.25,[win(-6),win(-1,2.4),win(4),win(7)],M.glass);
  wall('L1','wall_ext',M.ext,'x',-4,-9,9,F1+.25,H1,.25,[win(-6),win(0,3),win(6)],M.glass);
  wall('L1','wall_ext',M.ext,'z',-9,-12,-4,F1+.25,H1,.25,[win(-8)],M.glass);wall('L1','wall_ext',M.ext,'z',9,-12,-4,F1+.25,H1,.25,[win(-8)],M.glass);
  // Roofs with parapets: over the single-storey wings and over the first floor.
  const parapet=(x0,z0,x1,z1,y)=>{box('ROOF','parapet',M.parapet,x0,y,z0,x1,y+.9,z0+.25);box('ROOF','parapet',M.parapet,x0,y,z1-.25,x1,y+.9,z1);box('ROOF','parapet',M.parapet,x0,y,z0,x0+.25,y+.9,z1);box('ROOF','parapet',M.parapet,x1-.25,y,z0,x1,y+.9,z1);};
  box('ROOF','roof',M.roof,-9.2,H0,5,9.2,H0+.3,12.2);box('ROOF','roof',M.roof,-9.2,H0,-4,-4,H0+.3,5);box('ROOF','roof',M.roof,4,H0,-4,9.2,H0+.3,5);
  parapet(-9.2,5,9.2,12.2,H0+.3);
  box('ROOF','roof',M.roof,-9.2,H1,-12.2,9.2,H1+.3,-3.8);parapet(-9.2,-12.2,9.2,-3.8,H1+.3);
  camera('CAM_01_من أعلى',[0,70,.1],[0,0,0]);camera('CAM_02_المدخل',[-1,1.6,-16],[-1,1.6,-12]);
  camera('CAM_03_المجلس',[-6.5,F0+1.6,-10],[0,F0+1.4,-6]);camera('CAM_04_الصالة',[-6,F0+1.6,9],[0,F0+1.2,0]);
  camera('CAM_05_من الخارج',[-24,6,-30],[0,2,0]);
  return finish(merge);
}

// A distribution warehouse: a 60 x 40 m steel shed, racks, docks with sectional
// doors, an office block, asphalt yard, paths and a fence.
function warehouseScene(THREE,merge){
  const scene=new THREE.Scene(),{mat,box,wall,camera,finish}=builder(THREE,scene);
  const M={ground:mat('ground',0xd2c7ad),asphalt:mat('asphalt',0x55585c),path:mat('path',0xc9c2b2),stall:mat('stall',0xe8e4d6),
    fence:mat('fence',0x8d949a),slab:mat('slab',0xb9b6b0),ext:mat('wall_ext',0xb7bcc0),int:mat('wall_int',0xe4e1db),glass:mat('glass',0x78b2db,.45),
    sectional:mat('sectional',0x9aa3aa),dock:mat('dock',0x6f757b),rack:mat('rack',0x2f6db3),beam:mat('rack_beam',0xe58a1f),pallet:mat('pallet',0xb9905c),
    roof:mat('roof',0xa9aeb2),roofAdmin:mat('roof_admin',0xc9c5bc)};
  box('SITE','ground',M.ground,-50,-.1,-45,50,0,45);box('SITE','asphalt',M.asphalt,-40,0,20,40,.03,40);box('SITE','asphalt',M.asphalt,-40,0,-40,-32,.03,20);
  box('SITE','path',M.path,-32,0,-26,-30,.05,20);
  for(let i=0;i<10;i++)box('SITE','stall',M.stall,-28+i*3,.03,-36,-27.88+i*3,.04,-31);box('SITE','asphalt',M.asphalt,-30,0,-38,2,.03,-28);
  for(const [axis,fixed,from,to] of [['x',-44.8,-50,50],['x',44.8,-50,50],['z',-49.8,-44.8,44.8],['z',49.8,-44.8,44.8]])wall('SITE','fence',M.fence,axis,fixed,from,to,0,2.2,.08);
  const H=10;box('L0','slab',M.slab,-30,0,-20,30,.3,20);
  const docks=[-22,-14,-6,2,10,18].map(at=>({at,width:3.6,sill:0,head:4.2,door:true}));
  wall('L0','wall_ext',M.ext,'x',20,-30,30,.3,H,.25,docks,M.glass,M.sectional);
  wall('L0','wall_ext',M.ext,'x',-20,-30,30,.3,H,.25,[{at:-24,width:2,sill:0,head:2.6,door:true},{at:-18,width:4,sill:1,head:2.5}],M.glass,M.sectional);
  wall('L0','wall_ext',M.ext,'z',-30,-20,20,.3,H,.25,[{at:-10,width:4,sill:1,head:2.5},{at:0,width:4,sill:1,head:2.5}],M.glass);
  wall('L0','wall_ext',M.ext,'z',30,-20,20,.3,H,.25,[]);
  for(const at of [-22,-14,-6,2,10,18])box('L0','dock',M.dock,at-1.9,0,20,at+1.9,1.2,22.5);
  wall('L0','wall_int',M.int,'x',-12,-30,-16,.3,4,.15,[{at:-23,width:1,sill:0,head:2.2}]);wall('L0','wall_int',M.int,'z',-16,-20,-12,.3,4,.15,[]);
  for(let r=0;r<6;r++){
    const x=-12+r*6.5;
    for(const side of [0,1]){
      const x0=x+side*1.2;
      for(let b=0;b<=10;b++)box('L0','rack',M.rack,x0,.3,-16+b*2.7,x0+.1,8.3,-15.9+b*2.7);
      for(let l=0;l<4;l++){box('L0','rack_beam',M.beam,x0,.3+l*2+1.8,-16,x0+1.1,.3+l*2+1.95,11);
        for(let b=0;b<10;b++)if((b*7+l*3+r)%5)box('L0','pallet',M.pallet,x0+.05,.3+l*2+1.95,-15.7+b*2.7,x0+1.05,.3+l*2+3.3,-13.4+b*2.7);}
    }
  }
  box('ROOF','roof',M.roof,-30.4,H,-20.4,30.4,H+.4,20.4);box('ROOF','roof_admin',M.roofAdmin,-30,4,-20,-16,4.2,-12);
  camera('CAM_01_من أعلى',[0,120,.1],[0,0,0]);camera('CAM_02_المدخل',[-24,1.6,-26],[-24,2,-20]);
  camera('CAM_03_التخزين',[-1.8,1.7,14],[-1.8,3,-10]);camera('CAM_04_الاستلام والشحن',[-6,1.7,16],[10,2,12]);camera('CAM_05_من الخارج',[-60,14,-62],[0,3,0]);
  return finish(merge);
}
globalThis.ACSRealismModels={villaScene,warehouseScene};
})();
