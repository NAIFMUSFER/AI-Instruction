// Staging: the furniture of a staging plan (render/staging-plan.mjs) drawn as three.js meshes.
//
// PRESENTATION ONLY: nothing here is the design. Every object is named `PQ_…`, carries
// `userData.presentationOnly` and `userData.presentation_context`, and lives outside the model
// group, so it is never picked, measured, counted or exported.
//
// Cost: all the pieces of one storey that share a surface are ONE mesh (vertex colours carry
// the tones), so a furnished storey adds about a dozen draw calls whatever its room count.
// The module imports three.js alone and draws every shape itself; where the page has fetched
// real pieces (render/furniture-models.mjs) and passes them as `models`, a piece stands in for
// the drawn shape of some items, in the same place and box (one instanced mesh per piece part).
import * as THREE from 'three';
import {footprint,openSurfaces,surfaceOverlap} from './staging-plan.mjs';
import {modelFor,fitScale,plantScale,piecesByStorey,pendantGlobes,TALL} from './furniture-models.mjs';
import {tonePattern,wovenPattern} from './surface-patterns.mjs';
import {FITOUT_BUILD} from './interior-fitout.mjs';

export const STAGING_VERSION='acs-staging/1';

// ---------------------------------------------------------------- colours ----
const RGB=new Map();
function rgb(hex){let c=RGB.get(hex);if(!c){const k=new THREE.Color(hex);c=[k.r,k.g,k.b];RGB.set(hex,c);}return c;}
const mul=(c,f)=>[c[0]*f,c[1]*f,c[2]*f];
const mix=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t];
function seedOf(text){let h=2166136261;for(const ch of String(text)){h^=ch.codePointAt(0);h=Math.imul(h,16777619);}return h>>>0;}
function seeded(seed){let a=(seed>>>0)||1;return()=>{a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}

// One interior scheme per building, so its rooms read as one home.
const SCHEMES=[
  {name:'warm',sofa:'#c9bca4',accents:['#c08152','#34312e','#a88f6f'],wood:'#8d5f3f',woodDark:'#4d3324',rug:'#d8cfbf',rugLine:'#8f8371',curtain:'#ece6da',bedding:'#efe9de',majlis:'#c4b69c',trim:'#a98c5f',cabinet:'#d3cabb',floor:'#b9ac9a',
    ink:{ground:'#6b2a22',line:'#e6d3ab',deep:'#2f2622',warm:'#c08a4a',light:'#efe4cd',calm:'#d5c8b2',calmLine:'#a48f70'}},
  {name:'sand',sofa:'#b7a588',accents:['#a65f3e','#6f7b62','#c79a55'],wood:'#b58b5d',woodDark:'#65482f',rug:'#c8b598',rugLine:'#8c785c',curtain:'#e6dfd0',bedding:'#e9e2d5',majlis:'#7a2f2b',trim:'#c9a45c',cabinet:'#c9bda8',
    ink:{ground:'#742c22',line:'#ead7ae',deep:'#2b2320',warm:'#c9953f',light:'#f0e5cf',calm:'#cbb797',calmLine:'#94785a'}},
  {name:'sage',sofa:'#a7ad98',accents:['#5d6f56','#c59b62','#a8644a'],wood:'#c1a077',woodDark:'#584535',rug:'#bcc2ad',rugLine:'#6c7a60',curtain:'#e8e6da',bedding:'#eae8de',majlis:'#3f5a4c',trim:'#d0b274',cabinet:'#b5bda8',
    ink:{ground:'#3f5a4a',line:'#e3dcb6',deep:'#25302a',warm:'#b9824a',light:'#ece8d4',calm:'#bdc4ae',calmLine:'#7d8b70'}},
  {name:'slate',sofa:'#96a0a9',accents:['#34516c','#bd8848','#7c8a93'],wood:'#aa8662',woodDark:'#47392f',rug:'#a8b2ba',rugLine:'#586673',curtain:'#e6e8e9',bedding:'#e9eaea',majlis:'#33485f',trim:'#c9ab6c',cabinet:'#aeb8c0',
    ink:{ground:'#2f4763',line:'#dfe0d2',deep:'#1d2733',warm:'#b98546',light:'#eceae0',calm:'#a9b4bd',calmLine:'#66788a'}},
];
const COMMON={white:'#f3f1ec',paint:'#ecebe6',stone:'#e2dfd8',stoneDark:'#4a4a4c',steel:'#b9bcc0',chrome:'#d4d7da',black:'#232325',ceramic:'#f6f6f4',
  ceil:'#f3f0ea',ceilRecess:'#dcd5c9',floor:'#bdb3a4',glass:'#cfe3ea',mirror:'#dfe8ec',screen:'#111316',light:'#fff4dc',lightOff:'#e9e4d8',water:'#9fcbd6',terracotta:'#b46b47',basket:'#b9976a',
  leaf:['#587848','#6c8c52','#4a673f','#7a9a5c'],book:['#8a3b32','#2f4f6b','#d9c9a5','#44604a','#c98f3c','#3a3a3d','#e7e2d6'],cloth:['#e8e3da','#8c8f94','#33475a','#b98d6a','#d9d2c4','#5c6b5a'],
  // a working hall's
  rackBlue:'#2f5f8f',beam:'#e0782a',pallet:'#b38a58',carton:'#c19a6b',film:'#dfe5e8',forklift:'#e7aa1f',tire:'#1e1f21',steelDark:'#5c6167',epoxy:'#2b2e32',
  hazard:'#d23b2c',cool:'#dff0ff',partition:'#cfc8bb',locker:'#8a99a6',
  cars:['#e9e9e7','#9aa0a6','#2b2d31','#36506b','#7a1f22'],toys:['#d9473c','#f0b429','#3f7fbf','#4f9a5c']};
function palette(scheme,rng){
  const pick=list=>list[Math.floor(rng()*list.length)%list.length],accent=rgb(pick(scheme.accents)),sofa=rgb(scheme.sofa),C={};
  for(const[k,v]of Object.entries(COMMON))if(typeof v==='string')C[k]=rgb(v);
  return Object.assign(C,{sofa,accent,accentSoft:mix(accent,sofa,.45),cushion:rgb(pick(scheme.accents)),wood:rgb(scheme.wood),woodDark:rgb(scheme.woodDark),
    rug:rgb(scheme.rug),rugLine:rgb(scheme.rugLine),curtain:rgb(scheme.curtain),cabinet:rgb(scheme.cabinet),bedding:rgb(scheme.bedding),majlis:rgb(scheme.majlis),trim:rgb(scheme.trim),floor:rgb(scheme.floor||COMMON.floor),inkDeep:rgb(scheme.ink.deep),inkWarm:rgb(scheme.ink.warm),inkLight:rgb(scheme.ink.light),
    toys:COMMON.toys.map(rgb),leaf:()=>rgb(pick(COMMON.leaf)),book:()=>rgb(pick(COMMON.book)),cloth:()=>rgb(pick(COMMON.cloth)),pot:()=>rgb(pick(['#e8e3d9','#3b3b3d','#b46b47','#cfc6b6']))});
}

// ----------------------------------------------------------------- shapes ----
const TEMPLATES=new Map();
function template(key,make){
  let t=TEMPLATES.get(key);
  if(!t){const g=make();t={p:Array.from(g.attributes.position.array),n:Array.from(g.attributes.normal.array),i:Array.from(g.index.array),u:Array.from(g.attributes.uv.array),a:axes(key,g)};g.dispose();TEMPLATES.set(key,t);}
  return t;
}
// The face each vertex of a shape belongs to: 0, 1, 2 (across x, y, z of a box) or 3 (a turned
// side, laid out round the shape by its own coordinates).
function axes(key,g){
  const n=g.attributes.position.count;
  if(g.type==='BoxGeometry')return Array.from({length:n},(_,k)=>Math.floor(k/(n/6))>>1);
  return Array.from({length:n},(_,k)=>key.startsWith('cyl')&&Math.abs(g.attributes.normal.getY(k))>.99?1:3);
}
// A box with rounded edges: a 3x3x3 box whose inner grid lines sit one radius in from each
// face and whose edge and corner points are pulled onto the round, with normals to match.
function roundBox(w,h,d,r){
  const t=template('round',()=>new THREE.BoxGeometry(1,1,1,3,3,3)),n=t.p.length,p=new Array(n),nor=new Array(n),half=[w/2,h/2,d/2],c=[0,0,0],dl=[0,0,0];
  for(let i=0;i<n;i+=3){
    for(let k=0;k<3;k++){const v=t.p[i+k],s=v<0?-1:1;c[k]=s*(half[k]-r);dl[k]=Math.abs(v)>.4?s:0;}
    const l=Math.hypot(dl[0],dl[1],dl[2])||1;
    for(let k=0;k<3;k++){nor[i+k]=dl[k]/l;p[i+k]=c[k]+nor[i+k]*r;}
  }
  return{p,n:nor,i:t.i,u:t.u,a:t.a,s:[w,h,d]};
}

class Bin{constructor(){this.pos=[];this.nor=[];this.col=[];this.uv=[];this.idx=[];}}
// Surfaces whose pattern is one picture to a face (a carton); every other is laid out in metres.
const FACE_FIT=new Set(['carton','sadu']);
class Batch{
  constructor(){this.bins=new Map();}
  bin(key){let b=this.bins.get(key);if(!b){b=new Bin();this.bins.set(key,b);}return b;}
  emit(key,t,m,nm,col,sx=1,sy=1,sz=1,shift=0){
    const bin=this.bin(key),base=bin.pos.length/3,e=m.elements,k=nm.elements,p=t.p,n=t.n,fit=FACE_FIT.has(key),turn=6.2832*Math.max(sx,sz),dx=sx*(t.s?t.s[0]:1),dy=sy*(t.s?t.s[1]:1),dz=sz*(t.s?t.s[2]:1);
    for(let i=0;i<p.length;i+=3){
      const x=p[i],y=p[i+1],z=p[i+2],a=n[i],b=n[i+1],c=n[i+2];
      bin.pos.push(e[0]*x+e[4]*y+e[8]*z+e[12],e[1]*x+e[5]*y+e[9]*z+e[13],e[2]*x+e[6]*y+e[10]*z+e[14]);
      const nx=k[0]*a+k[3]*b+k[6]*c,ny=k[1]*a+k[4]*b+k[7]*c,nz=k[2]*a+k[5]*b+k[8]*c,l=Math.hypot(nx,ny,nz)||1;
      bin.nor.push(nx/l,ny/l,nz/l);bin.col.push(col[0],col[1],col[2]);
      const v=i/3,axis=t.a[v];
      if(axis===3)bin.uv.push(t.u[2*v]*(fit?1:turn),t.u[2*v+1]*(fit?1:sy));
      else{
        const a=axis===0?z*sz:x*sx,b=axis===1?z*sz:y*sy,wide=axis===0?dz:dx,high=axis===1?dz:dy;
        if(fit)bin.uv.push(a/wide+.5,b/high+.5);
        // the grain runs along the longer side of the face
        else if(wide>=high)bin.uv.push(a+shift,b+shift*.7);else bin.uv.push(b+shift,a+shift*.7);
      }
    }
    for(let i=0;i<t.i.length;i++)bin.idx.push(base+t.i[i]);
  }
  // A disc of light on a surface: bright in the middle, nothing at the rim (drawn additively).
  // `clip` ([x0,z0,x1,z1], the room's floor) keeps it on its own floor: a lamp near a wall threw
  // half its pool through the wall, and the night seen from outside showed it on the facade.
  fan(key,x,y,z,r,col,seg=20,clip=null){
    const bin=this.bin(key),base=bin.pos.length/3;
    const inside=clip&&x>clip[0]&&x<clip[2]&&z>clip[1]&&z<clip[3];
    bin.pos.push(x,y,z);bin.nor.push(0,1,0);bin.col.push(col[0],col[1],col[2]);bin.uv.push(0,0);
    for(let i=0;i<seg;i++){
      const a=i/seg*Math.PI*2,c=Math.cos(a),s=Math.sin(a);
      // along each spoke, as far as the floor goes
      const t=inside?Math.min(r,c>0?(clip[2]-x)/c:c<0?(clip[0]-x)/c:r,s>0?(clip[3]-z)/s:s<0?(clip[1]-z)/s:r):r;
      bin.pos.push(x+c*t,y,z+s*t);bin.nor.push(0,1,0);bin.col.push(0,0,0);bin.uv.push(0,0);
    }
    for(let i=0;i<seg;i++)bin.idx.push(base,base+1+(i+1)%seg,base+1+i);
  }
  // A quad that fades from one colour (edge a-b) to another (edge d-c): a wash of light.
  quad(key,a,b,c,d,near,far,ny=-1,uv=null){
    const bin=this.bin(key),base=bin.pos.length/3;
    for(const[k,[v,col]]of[[a,near],[b,near],[c,far],[d,far]].entries()){bin.pos.push(v[0],v[1],v[2]);bin.nor.push(0,ny,0);bin.col.push(col[0],col[1],col[2]);bin.uv.push(uv?uv[k][0]:0,uv?uv[k][1]:0);}
    bin.idx.push(base,base+1,base+2,base,base+2,base+3);
  }
  meshes(materials,name,mark){
    const out=[];
    for(const[key,bin]of this.bins){
      if(!bin.idx.length||!materials[key])continue;
      const g=new THREE.BufferGeometry(),count=bin.pos.length/3;
      g.setAttribute('position',new THREE.Float32BufferAttribute(bin.pos,3));
      g.setAttribute('normal',new THREE.Float32BufferAttribute(bin.nor,3));
      g.setAttribute('color',new THREE.Float32BufferAttribute(bin.col,3));
      if(materials[key].map)g.setAttribute('uv',new THREE.Float32BufferAttribute(bin.uv,2));
      g.setIndex(count>65535?new THREE.Uint32BufferAttribute(bin.idx,1):new THREE.Uint16BufferAttribute(bin.idx,1));
      g.computeBoundingSphere();g.computeBoundingBox();
      const mesh=new THREE.Mesh(g,materials[key]);mesh.name=`${name}|${key}`;
      mesh.castShadow=!NO_CAST.has(key);mesh.receiveShadow=!NO_RECEIVE.has(key);
      if(key==='pool'){mesh.renderOrder=3;mesh.visible=false;}
      if(key==='wash')mesh.renderOrder=3;
      if(key==='glass')mesh.renderOrder=2;
      mark(mesh);mesh.userData.surface=key;mesh.userData.triangles=bin.idx.length/3;out.push(mesh);
    }
    return out;
  }
}
const NO_CAST=new Set(['glass','glow','pool','rug','wash','floor','ceil','field','calm','border','quiet','sheer']),NO_RECEIVE=new Set(['glow','pool','wash']);

const ONE=[1,1,1];
// Scratch values are made with the first pen: loading this module builds no three.js object.
let _m,_q,_e,_v,_s,_n;
function scratch(){if(_m)return;_m=new THREE.Matrix4();_q=new THREE.Quaternion();_e=new THREE.Euler();_v=new THREE.Vector3();_s=new THREE.Vector3();_n=new THREE.Matrix3();}
// The pen draws parts in an item's own frame: x across, y up from the floor, z from its back
// (-d/2) to its front (+d/2). Heights are given as a bottom (y0) and a height.
class Pen{
  constructor(batch,detail){scratch();this.batch=batch;this.fine=detail>=.75;this.base=new THREE.Matrix4();}
  at(x,y,z,rot){this.base.makeRotationY(rot||0).setPosition(x,y,z);return this;}
  part(key,col,t,cx,cy,cz,sx,sy,sz,o){
    _e.set(o?.rx||0,o?.ry||0,o?.rz||0,'YXZ');_q.setFromEuler(_e);
    _m.compose(_v.set(cx,cy,cz),_q,_s.set(sx,sy,sz)).premultiply(this.base);_n.getNormalMatrix(_m);
    // each piece takes its own part of the pattern, so neighbours never repeat in step
    this.batch.emit(key,t,_m,_n,col,sx,sy,sz,((cx*7.3+cy*3.1+cz*5.7)%1+1)%1);
  }
  // A ring lying level (a lamp's hoop), and a gathered cloth hanging in folds.
  ring(key,col,cx,cy,cz,r,tube,o){
    const k=Math.round(tube/r*200)/200||.005,fine=this.fine;this.part(key,col,template(`ring:${k}:${fine}`,()=>new THREE.TorusGeometry(1,k,fine?8:5,fine?40:18).rotateX(Math.PI/2)),cx,cy,cz,r,r,r,o);
  }
  drape(key,col,cx,y0,cz,w,h,depth,folds,o){
    const n=this.fine?folds*6:folds*3;
    this.part(key,col,template(`drape:${folds}:${n}`,()=>{
      const g=new THREE.PlaneGeometry(1,1,n,1),p=g.attributes.position;
      for(let k=0;k<p.count;k++){const x=p.getX(k)+.5;p.setZ(k,.5*Math.sin(x*folds*6.2832)+.12*Math.sin(x*folds*2.7+1.3));}
      g.computeVertexNormals();return g;}),cx,y0+h/2,cz,w,h,depth,o);
  }
  // A woven panel lying level, x0..x1 by z0..z1: the pattern's own repeats, whole ones, across it.
  woven(key,x0,z0,x1,z1,y,ru,rv,turn=false){
    const v=(x,z)=>_v.set(x,y,z).applyMatrix4(this.base).toArray(),w=x1-x0,d=z1-z0,U=Math.max(1,Math.round((turn?d:w)/ru)),V=rv?Math.max(1,Math.round((turn?w:d)/rv)):1;
    this.batch.quad(key,v(x0,z1),v(x1,z1),v(x1,z0),v(x0,z0),ONE,ONE,1,turn?[[0,0],[0,V],[U,V],[U,0]]:[[0,0],[U,0],[U,V],[0,V]]);
  }
  box(key,col,cx,y0,cz,sx,h,sz,o){this.part(key,col,template('box',()=>new THREE.BoxGeometry(1,1,1)),cx,y0+h/2,cz,sx,h,sz,o);}
  rbox(key,col,cx,y0,cz,sx,h,sz,r,o){
    const rr=Math.min(r,sx/2-.002,h/2-.002,sz/2-.002);
    if(!this.fine||!(rr>.004))return this.box(key,col,cx,y0,cz,sx,h,sz,o);
    this.part(key,col,roundBox(sx,h,sz,rr),cx,y0+h/2,cz,1,1,1,o);
  }
  // An upright cylinder or cone (radius at the top, at the bottom); `o` may lay it down.
  cyl(key,col,cx,y0,cz,rTop,rBot,h,seg=12,o){
    const s=this.fine?seg:Math.max(5,seg>>1),ratio=Math.round((rBot?rTop/rBot:1)*100)/100;
    this.part(key,col,template(`cyl:${s}:${ratio}`,()=>new THREE.CylinderGeometry(ratio,1,1,s,1,false)),cx,y0+h/2,cz,rBot||rTop,h,rBot||rTop,o);
  }
  ball(key,col,cx,cy,cz,rx,ry,rz){
    const fine=this.fine;this.part(key,col,template(fine?'ball':'ball-low',()=>new THREE.SphereGeometry(1,fine?8:6,fine?6:4)),cx,cy,cz,rx,ry,rz);
  }
  // A frame of light on a level plane: full at the rectangle's edge, gone `g` inside it.
  frame(key,y,hw,hd,g,col){
    const out=[[-hw,-hd],[hw,-hd],[hw,hd],[-hw,hd]],inn=[[-hw+g,-hd+g],[hw-g,-hd+g],[hw-g,hd-g],[-hw+g,hd-g]];
    const v=([x,z])=>_v.set(x,y,z).applyMatrix4(this.base).toArray();
    for(let k=0;k<4;k++)this.batch.quad(key,v(out[k]),v(out[(k+1)%4]),v(inn[(k+1)%4]),v(inn[k]),col,[0,0,0]);
  }
  glow(x,z,r,col,y=.03){
    // the pen's own turn does not matter for a round pool: place it by the item's origin
    const e=this.base.elements;this.batch.fan('pool',e[12]+e[0]*x+e[8]*z,e[13]+y,e[14]+e[2]*x+e[10]*z,r,col,20,this.clip||null);
  }
}

// ------------------------------------------------------------ small pieces ----
function legs(P,key,col,w,d,h,inset=.06,t=.045){for(const sx of[-1,1])for(const sz of[-1,1])P.box(key,col,sx*(w/2-inset),0,sz*(d/2-inset),t,h,t);}
function books(P,C,x,y,z,len,rng){
  if(!P.fine)return;let u=x-len/2;
  while(u<x+len/2-.03){const t=.025+rng()*.03,h=.17+rng()*.09;P.box('paint',C.book(),u+t/2,y,z,t,h,.15);u+=t+.004;}
}
function stack(P,C,x,y,z,rng){if(!P.fine)return;for(let k=0;k<3;k++)P.box('paint',C.book(),x+(rng()-.5)*.02,y+k*.032,z,.26-k*.02,.03,.19-k*.01,{ry:(rng()-.5)*.5});}
function vase(P,C,x,y,z,rng){
  if(!P.fine)return;const col=C.pot();P.cyl('ceramic',col,x,y,z,.035,.06,.2,10);
  const turn=rng()*6;for(let k=0;k<7;k++)blade(P,C.leaf(),x,y+.19,z,.17+rng()*.08,.055,turn+k*2.4,.75+rng()*.65);
}
function tableLamp(P,C,x,y,z){
  P.cyl('ceramic',C.accentSoft,x,y,z,.03,.07,.2,10);P.cyl('metal',C.black,x,y+.2,z,.008,.008,.08,5);
  P.cyl('glow',C.lightOff,x,y+.26,z,.09,.13,.17,12);P.glow(x,z,.75,[.5,.38,.22],y+.012);
}
// One leaf from its stalk at (x,y,z): `len` long, `wid` wide, turned `yaw` round the stem and raised
// `rise` above the level; it folds along its middle and bends down towards its tip.
function blade(P,col,x,y,z,len,wid,yaw,rise){
  P.part('leaf',col,template(P.fine?'blade':'blade-low',()=>{
    const g=new THREE.PlaneGeometry(1,1,2,P.fine?5:3),p=g.attributes.position;
    for(let k=0;k<p.count;k++){const u=p.getX(k)*2,t=p.getY(k)+.5,w=.5*Math.sin(Math.PI*Math.min(1,.06+t*.94)**.8);p.setXYZ(k,u*w,Math.abs(u)*w*.3-.34*t*t,t);}
    g.computeVertexNormals();return g;}),x,y,z,wid,len,len,{ry:yaw,rx:-rise});
}
// How far from its stalk the tip of a blade raised `rise` stands, for each metre of its length.
const lean=rise=>Math.cos(rise)+.34*Math.sin(rise);
// Leaves in turn up a stem of height h, the lower ones longer and lying lower: none reaches past r.
function foliage(P,C,x,y,z,r,h,rng,n=6,wid=.42){
  let a=rng()*6;
  for(let k=0;k<n;k++){const t=(k+.5)/n,len=r*(1-.35*t)*(.85+rng()*.15);a+=2.4;blade(P,C.leaf(),x,y+h*t*.86,z,len,len*wid,a,.25+t*.95+(rng()-.5)*.3);}
}
// Cupboard fronts along x from x0 to x1: door joints and a handle to each door.
function fronts(P,C,x0,x1,y0,h,zFront,doorW=.6,handle='bar',joint=C.shade){
  const n=Math.max(1,Math.round((x1-x0)/doorW)),w=(x1-x0)/n;
  for(let k=1;k<n;k++)P.box('paint',joint,x0+k*w,y0+.01,zFront,.008,h-.02,.004);
  if(!P.fine)return;
  for(let k=0;k<n;k++){
    const hx=x0+(k+(k%2?.14:.86))*w;
    if(handle==='bar')P.box('metal',C.black,hx,y0+h*.5-.09,zFront+.012,.012,.18,.012);
    else P.box('metal',C.black,x0+(k+.5)*w,y0+h-.07,zFront+.012,Math.min(.22,w*.5),.012,.012);
  }
}
function drawers(P,C,x0,x1,y0,h,zFront,rows,cols=1,joint=C.woodDark){
  for(let r=1;r<rows;r++)P.box('paint',joint,(x0+x1)/2,y0+r*h/rows,zFront,x1-x0-.02,.008,.004);
  for(let c=1;c<cols;c++)P.box('paint',joint,x0+c*(x1-x0)/cols,y0+.01,zFront,.008,h-.02,.004);
  if(P.fine)for(let r=0;r<rows;r++)for(let c=0;c<cols;c++)P.box('metal',C.black,x0+(c+.5)*(x1-x0)/cols,y0+(r+.5)*h/rows,zFront+.01,.12,.012,.012);
}
function tap(P,C,x,y,z){P.cyl('chrome',C.chrome,x,y,z,.012,.014,.22,8);P.box('chrome',C.chrome,x,y+.2,z+.07,.02,.02,.15);}
function officeChair(P,C,x,z,ry){
  const o={ry},c=Math.cos(ry),s=Math.sin(ry),at=(dx,dz)=>[x+dx*c+dz*s,z-dx*s+dz*c];
  P.cyl('metal',C.black,x,0,z,.02,.28,.04,5);P.cyl('chrome',C.chrome,x,.04,z,.025,.025,.38,8);
  P.rbox('fabric',C.office,x,.42,z,.48,.08,.46,.03,o);const[bx,bz]=at(0,-.22);P.rbox('fabric',C.office,bx,.56,bz,.44,.5,.06,.03,{ry,rx:-.12});
}
function chairAt(P,C,x,z,ry,col){
  const c=Math.cos(ry),s=Math.sin(ry),at=(dx,dz)=>[x+dx*c+dz*s,z-dx*s+dz*c];
  for(const sx of[-1,1])for(const sz of[-1,1]){const[lx,lz]=at(sx*.19,sz*.2);P.box('wood',C.woodDark,lx,0,lz,.035,.44,.035,{ry});}
  P.rbox('fabric',col,x,.43,z,.45,.07,.46,.03,{ry});const[bx,bz]=at(0,-.215);P.rbox('fabric',col,bx,.5,bz,.43,.42,.05,.025,{ry,rx:-.1});
}

// --------------------------------------------------------------- builders ----
// Each draws one item of the plan: (pen at the item's origin, item, colours, rng).
const BUILD={
  // The chair and counter replace plain boxes in a measured design. Even
  // handles and upholstery stay inside the recorded bounding box.
  measured_chair(P,i,C){
    const {w,d,h}=i,seat=h*.51,t=Math.min(.04,w*.09,d*.09);
    legs(P,'wood',C.woodDark,w,d,seat-t,t*1.6,t);
    P.rbox('fabric',C.sofa,0,seat-t,0,w,t*1.9,d,.025);
    P.rbox('fabric',C.accentSoft,0,seat+t*.9,-d/2+t,w*.96,h-seat-t*.9,t*2,.026);
  },
  measured_case(P,i,C){
    const {w,d,h}=i,cover=Math.min(.05,h*.1),along=w>=d,n=Math.min(24,Math.ceil(Math.max(w,d)/.5));
    P.box('wood',C.woodDark,0,0,0,w-.08,.06,d-.08);
    P.rbox('wood',C.wood,0,.06,0,w-.04,h-.06-cover,d-.04,.009);
    P.rbox('stone',h>1.4?C.cabinet:C.stone,0,h-cover,0,w,cover,d,.008);
    for(let k=1;k<n;k++){
      const f=k/n-.5;
      P.box('wood',C.woodDark,along?w*f:0,.06,along?0:d*f,along?.009:w-.034,h-.06-cover,along?d-.034:.009);
    }
  },
  bed(P,i,C){
    const w=i.w-(i.measured?.14:.07),d=i.d,z0=-d/2,clin=i.clinical,hb=i.master?1.3:1.08,frame=clin?C.steel:C.woodDark;
    if(i.measured)P.base.scale(_s.set(1,i.h/(hb+.04),1));
    if(clin){P.box('metal',C.steel,0,.25,z0+.03,w,.65,.04);P.box('metal',C.steel,0,.25,d/2-.03,w,.4,.04);}
    else P.rbox(i.master?'fabric':'wood',i.master?C.accentSoft:C.wood,0,.04,z0+.05,i.w,hb,.1,.04);
    P.box(clin?'metal':'wood',frame,0,0,.05,w-.14,.12,d-.24);
    P.rbox(clin?'metal':'fabric',clin?C.steel:mix(C.sofa,C.woodDark,.25),0,.1,.05,w,.2,d-.1,.03);
    P.rbox('fabric',C.white,0,.3,.05,w-.03,.22,d-.13,.07);
    const fold=z0+.78;
    P.rbox('fabric',C.bedding,0,.44,(fold+d/2)/2,w+.05,.11,d/2-fold,.05);
    P.rbox('fabric',C.white,0,.475,fold+.13,w+.055,.085,.3,.04);
    const n=w>1.3?2:1,pw=n===2?(w-.16)/2:Math.min(.68,w-.2);
    for(let k=0;k<n;k++)P.rbox('fabric',C.white,n===2?(k?1:-1)*(pw/2+.03):0,.5,z0+.36,pw,.14,.42,.06,{rx:.42});
    if(!clin&&n===2&&P.fine)for(const s of[-1,1])P.rbox('fabric',s<0?C.accent:C.cushion,s*w*.19,.53,z0+.6,.42,.12,.32,.05,{rx:.6});
    if(!clin)P.rbox('fabric',C.accent,0,.54,d/2-.46,w+.07,.022,.52,.01);
  },
  nightstand(P,i,C){
    const w=i.w,d=i.d,h=i.h||.5;legs(P,'wood',C.woodDark,w,d,.1,.05,.035);
    P.rbox('wood',C.wood,0,.1,0,w,h-.1,d,.015);drawers(P,C,-w/2+.02,w/2-.02,.12,h-.14,d/2+.001,2);
    if(i.lamp)tableLamp(P,C,0,h,-.02);
  },
  wardrobe(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||2.4;
    if(i.open){
      // open dressing: uprights, shelves, a rail of hanging clothes
      P.box('wood',C.woodDark,0,0,0,w,.08,d-.04);P.box('wood',C.wood,0,h-.04,0,w,.04,d);P.box('wood',C.wood,0,.08,-d/2+.012,w,h-.12,.024);
      const bays=Math.max(1,Math.round(w/.95)),bw=w/bays;
      for(let k=0;k<=bays;k++)P.box('wood',C.wood,-w/2+k*bw,.08,0,.03,h-.12,d);
      for(let k=0;k<bays;k++){
        const x=-w/2+(k+.5)*bw;
        if(k%2===0){
          P.cyl('chrome',C.chrome,x,1.82,0,.012,.012,bw-.04,6,{rz:Math.PI/2});
          if(P.fine)for(let u=-bw/2+.1;u<bw/2-.08;u+=.075+R()*.03)P.box('fabric',C.cloth(),x+u,.82+R()*.25,0,.035,.98-R()*.2,d-.16);
          P.box('wood',C.wood,x,.5,0,bw-.03,.025,d-.02);
          if(P.fine)for(const sx of[-.18,.18])P.rbox('fabric',C.cloth(),x+sx,.525,0,.28,.16,d-.2,.03);
        }else for(let s=0;s<5;s++){
          const y=.4+s*.36;P.box('wood',C.wood,x,y,0,bw-.03,.025,d-.02);
          if(P.fine&&s<4)for(const sx of[-.2,.14])P.rbox('fabric',C.cloth(),x+sx,y+.025,0,.26,.06+R()*.12,d-.2,.02);
        }
      }
      return;
    }
    P.box('wood',C.woodDark,0,0,0,w-.04,.08,d-.06);P.box('paint',C.paint,0,.08,0,w,h-.08,d);
    fronts(P,C,-w/2,w/2,.1,h-.12,d/2+.001,.52,'bar');
  },
  dresser(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.8;legs(P,'wood',C.woodDark,w,d,.12,.06,.04);
    P.rbox('wood',C.wood,0,.12,0,w,h-.12,d,.015);drawers(P,C,-w/2+.02,w/2-.02,.14,h-.17,d/2+.001,3,2);
    vase(P,C,-w*.28,h,0,R);stack(P,C,w*.22,h,0,R);
  },
  bench(P,i,C){
    const w=i.w,d=i.d,h=i.h||.45;legs(P,'metal',C.black,w,d,h-.1,.05,.03);P.rbox('fabric',C.accentSoft,0,h-.11,0,w,.11,d,.04);
  },
  plant(P,i,C,R){
    const s=Math.min(i.w,i.d),h=i.h||1.4,pot=C.pot();
    P.cyl('ceramic',pot,0,0,0,s*.36,s*.27,.36,12);P.cyl('wood',C.woodDark,0,.33,0,s*.33,s*.33,.03,10);
    P.cyl('ceramic',pot,0,.34,0,s*.385,s*.375,.035,14);
    if(R()<.5){   // a palm: a few canes, arching fronds from the top of each
      const canes=P.fine?3:2,n=P.fine?8:5,turn=R()*6,tall=h-.35;
      for(let k=0;k<canes;k++){
        const a=turn+k*2.1,x=Math.cos(a)*s*.08,z=Math.sin(a)*s*.08,top=tall*(.56-k*.13);
        P.cyl('leaf',C.leaf(),x,.35,z,.011,.016,top,5);
        for(let j=0;j<n;j++){const rise=.72+.66*((j*.618)%1),len=Math.min(s*.62/lean(rise),(tall-top)*1.02);blade(P,C.leaf(),x,.35+top*(.93+.07*j/n),z,len*(.86+R()*.14),.07+len*.07,turn+j*2.4,rise);}
      }
      return;
    }
    // a small tree of broad leaves: two or three stems
    const stems=P.fine?3:2,turn=R()*6;
    for(let k=0;k<stems;k++){
      const a=turn+k*2.1,q=s*.09,x=Math.cos(a)*q,z=Math.sin(a)*q,top=(h-.5)*(1-k*.2);
      P.cyl('wood',C.woodDark,x,.35,z,.009,.014,top,5);foliage(P,C,x,.35+top*.22,z,s*.55,top*.86,R,P.fine?13:7);
    }
  },
  planter(P,i,C,R){
    const w=i.w,d=i.d,h=Math.min(i.h||.6,.5);
    P.rbox('stone',C.stoneDark,0,0,0,w,h,d,.02);P.box('wood',mul(C.woodDark,.5),0,h-.03,0,w-.06,.02,d-.06);
    const n=Math.max(1,Math.round(Math.max(w,d)/.5));
    for(let k=0;k<n;k++){const u=(k-(n-1)/2)*.5;const x=w>=d?u:0,z=w>=d?0:u,turn=R()*6,tall=.55+R()*.25;
      for(let j=0;j<(P.fine?9:5);j++){const rise=1.12+R()*.3;blade(P,C.leaf(),x+(R()-.5)*.1,h-.03,z+(R()-.5)*.1,Math.min(tall*(.7+R()*.35),(Math.min(w,d)*.5+.12)/lean(rise)),.075,turn+j*2.4,rise);}
      foliage(P,C,x,h-.03,z,Math.min(w,d)*.55,.2,R,P.fine?7:4);}
  },
  rug(P,i,C){
    const w=i.w,d=i.d;
    if(i.tone==='prayer'){
      P.box('rug',C.rug,0,.004,0,w,.012,d);const rows=i.rows||1,cols=Math.max(1,Math.floor(w/.72)),pd=d/rows;
      for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){const x=(c-(cols-1)/2)*(w/cols),z=-d/2+(r+.5)*pd;
        P.box('rug',(r+c)%2?C.majlis:mix(C.majlis,C.accent,.5),x,.016,z,.6,.006,Math.min(1.1,pd-.08));P.box('rug',C.trim,x,.022,z-Math.min(1.1,pd-.08)*.28,.3,.004,.3);}
      return;
    }
    if(i.tone==='runner'){P.box('rug',C.rugLine,0,.004,0,w,.012,d);const along=w>=d;P.box('rug',C.rug,0,.016,0,along?w-.16:w-.24,.004,along?d-.24:d-.16);return;}
    if(i.tone==='mat'){P.box('rug',mul(C.tire,1.3),0,.004,0,w,.02,d);return;}
    if(i.tone==='play'){
      if(!P.fine){P.box('rug',C.toys[2],0,.004,0,w,.03,d);return;}
      const nx=Math.max(1,Math.round(w/.6)),nz=Math.max(1,Math.round(d/.6));
      for(let a=0;a<nx;a++)for(let b=0;b<nz;b++)P.box('rug',mix(C.toys[(a+b)%4],C.white,.35),-w/2+(a+.5)*w/nx,.004,-d/2+(b+.5)*d/nz,w/nx-.01,.03,d/nz-.01);
      return;
    }
    if(C.woven&&Math.min(w,d)>1.1){
      // a knotted carpet: its field in whole repeats, a running border round it, a bound edge
      const b=Math.min(.34,Math.min(w,d)*.13),hw=w/2-.02,hd=d/2-.02,y=.0275,rich=i.tone==='accent',edge=rich?'border':'quiet';
      P.rbox('rug',rich?C.inkDeep:C.rugLine,0,.004,0,w,.022,d,.006);
      P.woven(rich?'field':'calm',-hw+b,-hd+b,hw-b,hd-b,y,.72,.72);
      for(const s of[-1,1]){P.woven(edge,-hw,s>0?hd-b:-hd,hw,s>0?hd:-hd+b,y,.42);P.woven(edge,s>0?hw-b:-hw,-hd+b,s>0?hw:-hw+b,hd-b,y,.42,0,true);}
      return;
    }
    const field=i.tone==='accent'?mix(C.rug,C.accent,.22):C.rug;
    P.rbox('rug',C.rugLine,0,.004,0,w,.014,d,.006);P.box('rug',field,0,.018,0,w-.22,.004,d-.22);
    if(P.fine&&Math.min(w,d)>1.6){P.box('rug',C.rugLine,0,.022,0,w-.5,.003,d-.5);P.box('rug',field,0,.025,0,w-.56,.003,d-.56);}
  },
  mat(P,i,C){P.rbox('rug',C.white,0,.004,0,i.w,.02,i.d,.008);},
  art(P,i,C,R){
    const w=i.w,h=i.h,y0=i.y-h/2;
    P.box('wood',C.woodDark,0,y0,.016,w,h,.03);P.box('paint',C.white,0,y0+.03,.034,w-.06,h-.06,.006);
    const n=2+Math.floor(R()*2),cols=[C.accent,C.sofa,C.wood,C.cushion,C.accentSoft];
    for(let k=0;k<n;k++){const bw=(w-.2)*(.3+R()*.3),bh=(h-.2)*(.3+R()*.4);P.box('paint',cols[(k+Math.floor(R()*5))%5],(R()-.5)*(w-.2-bw),y0+.1+R()*(h-.2-bh),.039+k*.002,bw,bh,.004);}
  },
  tvunit(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.5;legs(P,'metal',C.black,w,d,.14,.08,.03);
    P.rbox('wood',C.wood,0,.14,0,w,h-.14,d,.015);fronts(P,C,-w/2+.02,w/2-.02,.16,h-.18,d/2+.001,.5,'top',C.woodDark);
    vase(P,C,-w/2+.2,h,0,R);stack(P,C,w/2-.26,h,.02,R);
  },
  tv(P,i,C){
    const w=i.w,h=i.h,y0=i.y-h/2;P.box('screen',C.black,0,y0,.03,w,h,.045);P.box('screen',C.screen,0,y0+.015,.054,w-.03,h-.03,.004);
  },
  tv_stand(P,i,C){
    const w=i.w,h=Math.min(i.h||.75,.85);P.box('metal',C.black,0,0,0,w*.45,.02,.26);P.box('metal',C.black,0,.02,0,.06,1.25-h/2-.02,.04);
    P.box('screen',C.black,0,1.25-h/2,.01,w,h,.045);P.box('screen',C.screen,0,1.25-h/2+.015,.034,w-.03,h-.03,.004);
  },
  sofa(P,i,C){
    if(i.measured)P.base.scale(_s.set(1,i.h/.9,1));
    const w=i.w,d=i.d,chair=w<1.3,arm=chair?.14:.2,z0=-d/2,inner=w-2*arm,n=Math.max(1,Math.round(inner/.8)),sw=inner/n,col=chair?C.accentSoft:C.sofa;
    legs(P,'wood',C.woodDark,w,d,.1,.09,.05);
    P.rbox('fabric',col,0,.1,0,w,.28,d,.05);P.rbox('fabric',col,0,.1,z0+.12,w,.72,.24,.09);
    for(const sx of[-1,1])P.rbox('fabric',col,sx*(w/2-arm/2),.1,0,arm,.52,d,.07);
    for(let k=0;k<n;k++){const x=-inner/2+sw*(k+.5);
      P.rbox('fabric',mul(col,1.05),x,.37,.1,sw-.015,.14,d-.26,.055);
      P.rbox('fabric',mul(col,1.03),x,.5,z0+.3,sw-.04,.36,.15,.07,{rx:-.2});}
    if(!chair&&d>=.66){P.rbox('fabric',C.accent,-inner/2+.23,.5,z0+.42,.4,.38,.12,.05,{rx:-.32,ry:.3});P.rbox('fabric',C.cushion,inner/2-.23,.5,z0+.42,.4,.38,.12,.05,{rx:-.32,ry:-.3});}
  },
  coffee(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.4;
    if(i.square){
      // a low majlis table with a tray: pot and cups
      P.rbox('wood',C.woodDark,0,.06,0,w,h-.06,d,.02);P.box('wood',mul(C.woodDark,.6),0,0,0,w-.1,.06,d-.1);
      if(P.fine){P.cyl('metal',C.trim,0,h,0,.2,.2,.012,14);P.cyl('metal',C.trim,-.05,h+.012,0,.03,.055,.14,8);for(const a of[0,1.6,3.2])P.cyl('ceramic',C.white,.08+Math.cos(a)*.06,h+.012,Math.sin(a)*.07,.022,.018,.035,6);}
      return;
    }
    legs(P,'metal',C.black,w,d,h-.04,.05,.025);P.rbox('wood',C.wood,0,h-.045,0,w,.045,d,.015);P.box('wood',C.wood,0,.12,0,w-.14,.02,d-.14);
    stack(P,C,-w*.2,h,0,R);vase(P,C,w*.24,h,-.04,R);
  },
  floorlamp(P,i,C){
    const h=i.h||1.6;P.cyl('metal',C.black,0,0,0,.13,.14,.025,12);P.cyl('metal',C.black,0,.025,0,.012,.012,h-.3,6);
    P.cyl('glow',C.lightOff,0,h-.28,0,.15,.19,.28,14);P.glow(0,0,1.25,[.52,.4,.24]);
  },
  majlis(P,i,C){
    // floor seating round the wall: a low base, back cushions, an armrest between seats
    const w=i.w,d=i.d,z0=-d/2,n=Math.max(1,Math.round(w/.85)),sw=w/n;
    P.rbox('fabric',C.majlis,0,0,.02,w,.3,d-.04,.05);
    if(C.woven){const m=Math.max(1,Math.round((w-.08)/.36)),bw=(w-.08)/m;for(let k=0;k<m;k++)P.box('sadu',ONE,-w/2+.04+bw*(k+.5),.07,d/2-.019,bw,.17,.008);}
    else{P.box('fabric',C.trim,0,.1,d/2-.018,w-.04,.035,.006);P.box('fabric',C.trim,0,.21,d/2-.018,w-.04,.012,.006);}
    P.rbox('fabric',mul(C.majlis,1.12),0,.3,.08,w-.03,.06,d-.2,.025);
    for(let k=0;k<n;k++){const x=-w/2+sw*(k+.5);P.rbox('fabric',C.majlis,x,.34,z0+.14,sw-.03,.44,.18,.07,{rx:-.14});
      // Woven band and lozenge, kept inside the seat footprint at both detail levels.
      if(C.woven){if(sw>.38)P.rbox('sadu',ONE,x+(k%2?.05:-.05),.4,z0+.33,Math.min(.44,sw-.2),.34,.11,.045,{rx:-.26,ry:k%2?-.1:.1});}
      else if(sw>.38&&d>.35){
        P.box('fabric',C.trim,x,.538,z0+.235,sw-.13,.028,.012,{rx:-.14});
        P.box('fabric',C.trim,x,.493,z0+.241,.115,.115,.012,{rx:-.14,rz:Math.PI/4});
        P.box('fabric',C.majlis,x,.52,z0+.249,.06,.06,.012,{rx:-.14,rz:Math.PI/4});
      }
    }
    for(let k=1;k<n;k+=2)P.rbox('fabric',mul(C.majlis,.9),-w/2+sw*k,.36,.02,.2,.2,d-.3,.07);
    if(w>1&&d>.6&&!C.woven)for(const sx of[-1,1])P.rbox('fabric',C.trim,sx*(w/2-.3),.4,z0+.36,.36,.34,.1,.04,{rx:-.3});
  },
  dining_table(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.76;
    for(const sx of[-1,1])for(const sz of[-1,1])P.cyl('wood',C.woodDark,sx*(w/2-.12),0,sz*(d/2-.1),.035,.022,h-.04,8);
    P.rbox('wood',C.wood,0,h-.045,0,w,.045,d,.018);
    if(P.fine){P.box('fabric',C.curtain,0,h+.001,0,w*.62,.004,.32);vase(P,C,0,h+.004,0,R);for(const sx of[-1,1])P.cyl('ceramic',C.white,sx*w*.22,h+.004,0,.09,.06,.045,10);}
  },
  table(P,i,C){const w=i.w,d=i.d,h=i.h||.75;legs(P,'wood',C.woodDark,w,d,h-.04,.07,.05);P.rbox('wood',C.wood,0,h-.045,0,w,.045,d,.015);},
  chair(P,i,C){chairAt(P,C,0,0,0,i.given?C.sofa:C.accentSoft);},
  pendant(P,i,C){
    // a row of shades over the table, hung from the ceiling
    const top=i.y,low=1.62,n=i.w>.8?3:1;
    for(let k=0;k<n;k++){const x=(k-(n-1)/2)*(i.w/2.2);P.cyl('metal',C.black,x,low+.2,0,.004,.004,top-low-.2,4);P.cyl('glow',C.lightOff,x,low,0,.05,.14,.2,12);P.cyl('metal',C.black,x,low+.2,0,.03,.05,.03,8);}
    P.cyl('metal',C.black,0,top-.02,0,.06,.06,.02,8);P.glow(0,0,1.5,[.6,.46,.27],.8);
  },
  sideboard(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.82;legs(P,'metal',C.black,w,d,.16,.07,.03);
    P.rbox('wood',C.wood,0,.16,0,w,h-.16,d,.015);fronts(P,C,-w/2+.02,w/2-.02,.18,h-.2,d/2+.001,.53,'top',C.woodDark);
    tableLamp(P,C,-w/2+.22,h,0);vase(P,C,w/2-.25,h,0,R);
  },
  console(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.82;for(const sx of[-1,1]){P.box('metal',C.black,sx*(w/2-.04),0,0,.025,h-.04,d-.04);}
    P.rbox('wood',C.wood,0,h-.04,0,w,.04,d,.012);P.box('metal',C.black,0,.16,0,w-.08,.015,d-.06);
    vase(P,C,w*.28,h,0,R);stack(P,C,-w*.2,h,0,R);
    if(P.fine)for(const sx of[-.2,.2])P.rbox('fabric',C.basket?C.basket:C.wood,sx,.175,0,.3,.22,d-.1,.03);
  },
  mirror(P,i,C){
    const w=i.w,h=i.h,y=i.y;
    if(i.round){P.cyl('metal',C.black,0,y-.015,.02,w/2+.02,w/2+.02,.03,24,{rx:Math.PI/2});P.cyl('mirror',C.mirror,0,y-.004,.04,w/2,w/2,.008,24,{rx:Math.PI/2});}
    else{P.box('metal',C.black,0,y-h/2,.015,w+.03,h+.03,.025);P.box('mirror',C.mirror,0,y-h/2+.015,.03,w,h,.006);}
  },
  kitchen_run(P,i,C){
    const w=i.w,d=i.d,sg=i.edge==='S'||i.edge==='W'?-1:1,zf=d/2-.02,fw=.75;
    // the stretch of worktop, short of the fridge that stands at one end of the run
    let x0=-w/2,x1=w/2,fx=null;
    if(i.fridge){const hi=(i.fridge==='end')===(sg>0);fx=hi?w/2-fw/2:-w/2+fw/2;if(hi)x1-=fw;else x0+=fw;}
    const cx=(x0+x1)/2,len=x1-x0;
    P.box('paint',C.shade,cx,0,-.03,len-.02,.1,d-.12);P.box('paint',C.cabinet,cx,.1,-.01,len,.78,d-.04);
    fronts(P,C,x0,x1,.11,.76,zf,.6,'top');
    P.rbox('stone',C.stone,cx,.88,0,len+.01,.04,d+.02,.008);for(const[a,b,sh]of i.splash||[[-w/2,w/2,.5]]){const s0=Math.max(x0,Math.min(sg*a,sg*b)),s1=Math.min(x1,Math.max(sg*a,sg*b));if(s1-s0>.03)P.box('stone',C.stone,(s0+s1)/2,.92,-d/2+.012,s1-s0,sh,.018);}
    if(i.sink!=null){const sx=sg*i.sink;P.box('metal',C.steel,sx,.905,.02,.52,.018,.38);P.box('metal',mul(C.steel,.55),sx,.912,.02,.44,.012,.3);tap(P,C,sx,.92,-.2);}
    if(i.hob!=null){const hx=sg*i.hob;P.box('screen',C.screen,hx,.92,.02,.58,.008,.48);
      if(P.fine)for(const ax of[-.14,.14])for(const az of[-.11,.11])P.cyl('metal',mul(C.steel,.5),hx+ax,.928,.02+az,.07,.07,.004,12);
      P.box('metal',C.steel,hx,1.62,-d/2+.2,.6,.06,.4);P.box('metal',C.steel,hx,1.68,-d/2+.13,.24,.6,.24);}
    if(fx!==null){P.rbox('metal',C.steel,fx,.02,-.01,fw-.05,1.98,d-.04,.02);P.box('paint',C.shade,fx,1.18,zf,fw-.07,.008,.004);
      for(const y of[.75,1.45])P.box('metal',C.black,fx-(fw/2-.1)*(fx>0?1:-1),y,zf+.02,.016,.36,.016);}
    for(const[a,b]of i.upper||[]){const u0=Math.min(sg*a,sg*b),u1=Math.max(sg*a,sg*b);if(u1-u0<.3)continue;
      P.box('paint',C.paint,(u0+u1)/2,1.48,-d/2+.18,u1-u0,.74,.34);fronts(P,C,u0,u1,1.49,.72,-d/2+.351,.6,'top');
      P.box('glow',C.lightOff,(u0+u1)/2,1.47,-d/2+.2,u1-u0-.1,.008,.03);}
  },
  island(P,i,C){
    const w=i.w,d=i.d;P.box('paint',C.shade,0,0,-.06,w-.1,.1,d-.3);P.box('wood',C.woodDark,0,.1,-.08,w-.04,.78,d-.2);
    P.rbox('stone',C.stone,0,.88,0,w+.04,.045,d+.04,.01);
    const n=i.stools||0;for(let k=0;k<n;k++){const x=(k-(n-1)/2)*(w/(n+.3)),z=d/2+.24;
      P.cyl('metal',C.black,x,0,z,.02,.17,.02,10);P.cyl('metal',C.black,x,.02,z,.016,.016,.62,6);P.cyl('metal',C.black,x,.28,z,.13,.13,.012,10);P.cyl('fabric',C.accentSoft,x,.64,z,.17,.16,.06,12);}
    if(P.fine){P.cyl('ceramic',C.white,-w*.25,.925,0,.15,.09,.07,12);for(let k=0;k<3;k++)P.ball('leaf',[.72,.45,.12],-w*.25+(k-1)*.06,1,k%2*.05-.02,.045,.045,.045);}
    P.glow(0,0,1.4,[.5,.4,.26],.95);
  },
  cabinet(P,i,C){
    const w=i.w,d=i.d,h=i.h||.9;
    if(h>1.3){P.box('paint',C.cabinet,0,0,0,w,h,d);fronts(P,C,-w/2,w/2,.02,h-.04,d/2+.001,.55,'bar');return;}
    P.box('paint',C.shade,0,0,-.02,w-.02,.1,d-.08);P.box('paint',C.cabinet,0,.1,0,w,h-.14,d-.02);fronts(P,C,-w/2,w/2,.11,h-.16,d/2-.008,.6,'top');
    P.rbox('stone',C.stone,0,h-.04,0,w+.01,.04,d+.02,.008);
  },
  fridge(P,i,C){
    const w=i.w,d=i.d,h=i.h||1.85;P.rbox('metal',C.steel,0,.02,0,w,h-.02,d,.02);P.box('paint',C.shade,0,h*.62,d/2+.001,w-.02,.008,.004);
    for(const y of[h*.36,h*.72])P.box('metal',C.black,-(w/2-.09),y,d/2+.02,.016,.3,.016);
  },
  oven(P,i,C){
    const w=i.w,d=i.d,h=i.h||.9;P.box('metal',C.steel,0,0,0,w,h,d);P.box('screen',C.screen,0,.18,d/2+.001,w-.1,h-.42,.006);
    P.box('metal',C.black,0,h-.2,d/2+.02,w-.14,.016,.016);P.box('screen',C.screen,0,h,0,w-.04,.008,d-.06);
    if(P.fine)for(const ax of[-.14,.14])for(const az of[-.12,.12])P.cyl('metal',mul(C.steel,.5),ax,h+.008,az,.065,.065,.004,12);
  },
  washer(P,i,C){
    const w=i.w,d=i.d,h=i.h||.85;P.rbox('paint',C.white,0,0,0,w,h,d,.015);
    P.cyl('chrome',C.chrome,0,h*.48-.015,d/2+.004,.19,.19,.03,16,{rx:Math.PI/2});
    P.cyl('screen',C.screen,0,h*.48-.015,d/2+.012,.15,.15,.03,16,{rx:Math.PI/2});P.box('screen',C.screen,w*.18,h-.1,d/2+.002,w*.4,.05,.004);
  },
  sink_unit(P,i,C){
    const w=i.w,d=i.d,h=i.h||.9;P.box('paint',C.shade,0,0,-.02,w-.02,.1,d-.08);P.box('paint',C.cabinet,0,.1,0,w,h-.14,d-.02);fronts(P,C,-w/2,w/2,.11,h-.16,d/2-.008,.6,'top');
    P.rbox('stone',C.stone,0,h-.04,0,w+.01,.04,d+.02,.008);P.box('metal',C.steel,0,h-.012,.02,w-.14,.016,d-.2);P.box('metal',mul(C.steel,.55),0,h-.006,.02,w-.22,.012,d-.28);tap(P,C,0,h,-d/2+.08);
  },
  laundry_run(P,i,C){
    const w=i.w,d=i.d,n=Math.max(1,Math.min(2,Math.floor(w/.62))),rest=w-n*.62;let x=-w/2;
    for(let k=0;k<n;k++){const cx=x+.31;P.rbox('paint',C.white,cx,.01,0,.6,.85,d-.06,.015);
      P.cyl('chrome',C.chrome,cx,.415,d/2-.025,.19,.19,.03,16,{rx:Math.PI/2});P.cyl('screen',C.screen,cx,.415,d/2-.018,.15,.15,.03,16,{rx:Math.PI/2});
      P.box('screen',C.screen,cx+.1,.77,d/2-.028,.24,.05,.004);x+=.62;}
    if(rest>.35){const cx=x+rest/2;P.box('paint',C.shade,cx,0,-.03,rest-.02,.1,d-.12);P.box('paint',C.cabinet,cx,.1,-.01,rest,.78,d-.04);fronts(P,C,x,x+rest,.11,.76,d/2-.02,.6,'top');
      if(rest>.6){P.box('metal',C.steel,cx,.905,.02,Math.min(.5,rest-.14),.018,.36);tap(P,C,cx,.92,-.2);}}
    P.rbox('stone',C.stone,0,.88,0,w+.01,.04,d+.02,.008);
    if(P.fine){P.rbox('fabric',C.basket,-w/2+.28,.92,0,.36,.24,.3,.04);P.rbox('fabric',C.white,-w/2+.28,1.12,0,.3,.06,.24,.03);}
  },
  shower(P,i,C){
    const w=i.w,s=i.d||w,wl=i.walls||['N','W'],gx=wl.includes('W')?1:-1,gz=wl.includes('N')?1:-1,h=1.95;
    P.rbox('ceramic',C.ceramic,0,0,0,w,.05,s,.015);P.box('ceramic',mul(C.ceramic,.86),0,.05,0,w-.12,.004,s-.12);
    // Leave the approach selected by the layout open, with a full-height
    // pane on the other side. The top rail spans both sides.
    const side=i.entry===wl[1],opening=.6;
    P.box('glass',C.glass,gx*(w/2-.008),.05,side?-gz*opening/2:0,.012,h,side?s-opening:s-.02);
    P.box('glass',C.glass,side?0:-gx*opening/2,.05,gz*(s/2-.008),side?w-.02:w-opening,h,.012);
    P.box('chrome',C.chrome,gx*(w/2-.008),h+.05,0,.02,.02,s);P.box('chrome',C.chrome,0,h+.05,gz*(s/2-.008),w,.02,.02);
    P.cyl('chrome',C.chrome,-gx*(w/2-.07),.9,-gz*(s/2-.07),.012,.012,1.2,6);P.cyl('chrome',C.chrome,-gx*(w/2-.2),2.06,-gz*(s/2-.2),.11,.11,.015,12);
    P.box('chrome',C.chrome,-gx*(w/2-.135),2.085,-gz*(s/2-.135),.02,.02,.2,{ry:gx*gz>0?Math.PI/4:-Math.PI/4});
  },
  bathtub(P,i,C){
    const w=i.w,d=i.d,h=i.h||.58;P.rbox('ceramic',C.ceramic,0,0,0,w,h,d,.09);P.rbox('ceramic',mul(C.ceramic,.8),0,h-.022,0,w-.16,.024,d-.16,.01);
    P.rbox('ceramic',mix(C.water,C.ceramic,.5),0,h-.012,0,w-.26,.016,d-.26,.006);tap(P,C,w/2-.2,h,-d/2+.07);
  },
  vanity(P,i,C){
    const w=i.w,d=i.d,zb=-d/2;
    P.box('wood',C.wood,0,.3,0,w,.5,d-.02);drawers(P,C,-w/2+.02,w/2-.02,.32,.46,d/2-.008,2,w>1?2:1);
    P.rbox('stone',C.stone,0,.8,0,w+.01,.035,d+.01,.008);
    const bowl=Math.min(.32,d-.14),two=i.bowls===2,wide=Math.min(.46,w-.14);
    for(const x of two?[-w/4,w/4]:[0]){P.rbox('ceramic',C.ceramic,x,.835,.04,wide,.12,bowl,.05);P.rbox('ceramic',mul(C.ceramic,.82),x,.94,.04,wide-.1,.018,bowl-.1,.006);tap(P,C,x,.835,zb+.06);}
    // rolled hand towels on the stone, between the bowls or beside the one
    if(i.towels){const x=two?0:w/2-.12;for(let k=0;k<3;k++)P.rbox('fabric',k?C.white:C.accentSoft,x,.837+(k===2?.062:0),k===2?.03:-.02+k*.09,.16,.066,.075,.028);}
    const wall=zb-(i.back||0);
    if(!i.bare){P.box('metal',C.black,0,1.08,wall+.012,w-.04,.84,.02);P.box('mirror',C.mirror,0,1.095,wall+.024,w-.07,.81,.006);P.box('glow',C.lightOff,0,1.95,wall+.03,w-.2,.035,.04);}
    P.glow(0,0,.9,[.42,.4,.36],.86);
  },
  wc(P,i,C){
    const zb=-i.d/2;P.rbox('ceramic',C.ceramic,0,.36,zb+.09,.38,.42,.17,.03);P.box('chrome',C.chrome,0,.7,zb+.18,.1,.06,.006);
    P.rbox('ceramic',C.ceramic,0,0,zb+.42,.36,.4,.52,.11);P.rbox('ceramic',C.white,0,.4,zb+.43,.37,.03,.48,.012);
  },
  shelving(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||1.9,n=i.retail?5:4,key=i.retail?'paint':'metal',col=i.retail?C.paint:C.steel;
    for(const sx of[-1,1])for(const sz of[-1,1])P.box(key,i.retail?C.paint:C.black,sx*(w/2-.02),0,sz*(d/2-.02),.03,h,.03);
    if(i.retail)P.box('paint',C.paint,0,.1,-d/2+.01,w-.04,h-.1,.012);
    for(let s=0;s<=n;s++){const y=.12+s*(h-.2)/n;P.box(key,col,0,y,0,w-.02,.025,d-.02);
      if(s===n)continue;const top=(h-.2)/n-.06;let u=-w/2+.06;
      while(u<w/2-.14){const bw=i.retail?.1+R()*.06:.22+R()*.2,bh=Math.min(top,i.retail?.14+R()*.1:.16+R()*.2);
        if(u+bw>w/2-.04)break;if(P.fine||R()>.3)P.box(i.retail?'paint':'fabric',i.retail?C.book():R()>.5?C.basket:C.cloth(),u+bw/2,y+.025,0,bw-.012,bh,d-.1);u+=bw+(i.retail?.008:.04);}}
  },
  bookshelf(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||2,n=5;P.box('wood',C.wood,0,.06,-d/2+.01,w,h-.06,.02);for(const sx of[-1,1])P.box('wood',C.wood,sx*(w/2-.014),0,0,.028,h,d);
    for(let s=0;s<=n;s++){const y=.06+s*(h-.09)/n;P.box('wood',C.wood,0,y,0,w-.03,.028,d-.01);
      if(s<n){if(R()>.25)books(P,C,(R()-.5)*.2,y+.028,.03,w*(.45+R()*.3),R);else vase(P,C,(R()-.5)*.3,y+.028,.02,R);}}
  },
  desk(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.76;
    for(const sx of[-1,1])P.box('metal',C.black,sx*(w/2-.03),0,0,.03,h-.04,d-.1);P.rbox('wood',C.wood,0,h-.04,0,w,.04,d,.012);
    P.box('wood',C.wood,w/2-.24,.18,0,.4,h-.22,d-.1);drawers(P,C,w/2-.43,w/2-.05,.2,h-.26,d/2-.049,3);
    if(i.monitor){P.box('metal',C.black,-.1,h,-d/2+.16,.2,.012,.14);P.box('metal',C.black,-.1,h,-d/2+.14,.03,.12,.02);P.box('screen',C.black,-.1,h+.1,-d/2+.16,.58,.34,.02);P.box('screen',C.screen,-.1,h+.112,-d/2+.171,.56,.316,.003);
      P.box('paint',C.black,-.1,h,.08,.38,.012,.12);}
    if(P.fine){stack(P,C,-w/2+.2,h,-.05,R);}
    if(i.chair)officeChair(P,C,-.1,d/2+.36,Math.PI);
  },
  office_chair(P,i,C){officeChair(P,C,0,0,0);},
  desk_island(P,i,C){
    // four desks, two facing two, a low screen between them
    const w=i.w,d=i.d;P.box('fabric',C.accentSoft,0,.6,0,w-.1,.5,.03);
    for(const sz of[-1,1]){P.rbox('wood',C.wood,0,.72,sz*d/4,w,.035,d/2-.03,.01);
      for(const sx of[-1,0,1])P.box('metal',C.black,sx*(w/2-.03),0,sz*d/4,.03,.72,d/2-.1);
      for(const sx of[-1,1]){const x=sx*w/4;P.box('metal',C.black,x,.755,sz*.14,.03,.1,.02);P.box('screen',C.black,x,.85,sz*.14,.52,.31,.02);P.box('screen',C.screen,x,.86,sz*.152,.5,.29,.003);
        P.box('paint',C.black,x,.755,sz*.36,.36,.01,.12);officeChair(P,C,x,sz*(d/2+.32),sz>0?Math.PI:0);}}
  },
  meeting_table(P,i,C){
    const w=i.w,d=i.d,n=i.chairs||2;for(const sx of[-1,1])P.box('metal',C.black,sx*(w/2-.5),0,0,.08,.72,d*.5);
    P.rbox('wood',C.wood,0,.72,0,w,.04,d,.018);
    for(let k=0;k<n;k++){const x=(k-(n-1)/2)*(w/n);officeChair(P,C,x,d/2+.3,Math.PI);officeChair(P,C,x,-d/2-.3,0);}
  },
  outdoor_table(P,i,C){
    const r=Math.min(i.w,i.d)/2,h=i.h||.5;P.cyl('metal',C.black,0,0,0,.02,r*.6,.02,10);P.cyl('metal',C.black,0,.02,0,.02,.02,h-.05,6);P.cyl('wood',C.wood,0,h-.03,0,r,r,.03,16);
  },
  outdoor_chair(P,i,C){
    const w=i.w,d=i.d;legs(P,'wood',C.woodDark,w,d,.3,.05,.045);P.box('wood',C.woodDark,0,.26,0,w,.05,d);P.box('wood',C.woodDark,0,.3,-d/2+.03,w,.42,.05,{rx:-.12});
    for(const sx of[-1,1])P.box('wood',C.woodDark,sx*(w/2-.03),.31,0,.05,.2,d);
    P.rbox('fabric',C.curtain,0,.31,.03,w-.12,.1,d-.12,.04);P.rbox('fabric',C.curtain,0,.4,-d/2+.12,w-.14,.32,.09,.04,{rx:-.15});
  },
  outdoor_sofa(P,i,C){
    const w=i.w,d=i.d,n=Math.max(2,Math.round(w/.7)),sw=(w-.12)/n;P.box('wood',C.woodDark,0,.04,0,w,.26,d);P.box('wood',C.woodDark,0,.3,-d/2+.04,w,.42,.07,{rx:-.1});
    for(const sx of[-1,1])P.box('wood',C.woodDark,sx*(w/2-.03),.3,0,.06,.24,d);
    for(let k=0;k<n;k++){const x=-w/2+.06+sw*(k+.5);P.rbox('fabric',C.curtain,x,.3,.04,sw-.02,.12,d-.16,.045);P.rbox('fabric',C.curtain,x,.42,-d/2+.16,sw-.03,.34,.12,.05,{rx:-.16});}
    if(P.fine)P.rbox('fabric',C.accent,-w/2+.3,.44,-d/2+.3,.38,.36,.1,.04,{rx:-.3,ry:.3});
  },
  exam_couch(P,i,C){
    const w=i.w,d=i.d,h=i.h||.7;legs(P,'metal',C.steel,w,d,h-.1,.08,.04);P.box('metal',C.steel,0,h-.14,0,w-.1,.04,d-.1);
    P.rbox('fabric',mix(C.water,C.white,.4),0,h-.1,0,w,.1,d,.035);P.rbox('fabric',C.white,-w/2+.25,h,0,.4,.07,d-.16,.03);
  },
  counter(P,i,C){
    const w=i.w,d=i.d,h=i.h||1;P.box('wood',C.wood,0,0,0,w,h-.04,d-.04);P.box('fabric',C.accentSoft,0,.1,d/2-.015,w-.2,h-.3,.012);P.rbox('stone',C.stone,0,h-.04,0,w+.04,.04,d+.03,.01);
  },
  // A plastered ceiling; with `tray`, a dropped band round the room and light washing out of it.
  ceiling(P,i,C){
    const w=i.w,d=i.d,t=.012,y=i.y-t;
    if(!i.tray){P.box('ceil',C.ceil,0,y,0,w,t,d);return;}
    const bw=i.band,bd=i.drop,yb=y-bd;
    P.box('ceil',C.ceilRecess,0,y,0,w-2*bw+.02,t,d-2*bw+.02);
    P.box('ceil',C.ceil,0,yb,-d/2+bw/2,w,bd+t,bw);P.box('ceil',C.ceil,0,yb,d/2-bw/2,w,bd+t,bw);
    P.box('ceil',C.ceil,-w/2+bw/2,yb,0,bw,bd+t,d-2*bw);P.box('ceil',C.ceil,w/2-bw/2,yb,0,bw,bd+t,d-2*bw);
    const hw=w/2-bw,hd=d/2-bw;P.frame('wash',y-.003,hw,hd,Math.min(.9,Math.min(hw,hd)*.85),[.34,.29,.2]);
  },
  // A stone floor laid in large slabs, each a shade of its own.
  floor(P,i,C,R){
    const w=i.w,d=i.d,h=.008;
    if(!P.fine){P.box('floor',C.floor,0,0,0,w,h,d);return;}
    const nx=Math.max(1,Math.round(w/1.2)),nz=Math.max(1,Math.round(d/1.2)),sx=w/nx,sz=d/nz;
    for(let a=0;a<nx;a++)for(let b=0;b<nz;b++)P.box('floor',mul(C.floor,.97+R()*.06),-w/2+(a+.5)*sx,0,-d/2+(b+.5)*sz,sx-.004,h,sz-.004);
  },
  ceiling_lamp(P,i,C){
    // the design's own light point: a shallow drum against the ceiling
    P.cyl('paint',C.white,0,i.y-.014,0,.2,.2,.014,20);P.cyl('glow',C.lightOff,0,i.y-.068,0,.165,.185,.054,20);P.glow(0,0,1.7,[.5,.4,.26]);
  },
  downlight(P,i,C){
    P.cyl('paint',C.white,0,i.y-.008,0,.085,.085,.008,12);P.cyl('glow',C.lightOff,0,i.y-.013,0,.062,.062,.006,12);P.glow(0,0,1.25,[.34,.27,.17]);
  },
  curtain(P,i,C){
    // a slim white track over the window, its panels gathered under it on each side; a thin
    // black rod against a white ceiling read as a line drawn across the picture
    const top=i.top,sg=i.edge==='S'||i.edge==='W'?-1:1,pw=.36,[a,b]=i.rail;
    P.box('paint',C.white,sg*(a+b)/2,top-.01,.045,b-a,.05,.1);
    for(const[at,drop]of[[i.hung[0],i.left],[i.hung[1],i.right]]){
      if(drop==null)continue;const cx=sg*at,h=top+.02-drop;
      P.drape('cloth',C.curtain,cx,drop,.045,pw,h,.06,5);
    }
  },
  lounger(P,i,C){
    const w=i.w,d=i.d;legs(P,'wood',C.woodDark,w,d-.3,.22,.05,.05);P.box('wood',C.woodDark,0,.2,.1,w,.05,d*.68);P.box('wood',C.woodDark,0,.33,-d/2+d*.17,w,.05,d*.36,{rx:.5});
    P.rbox('fabric',C.curtain,0,.25,.12,w-.06,.07,d*.64,.03);P.rbox('fabric',C.curtain,0,.385,-d/2+d*.18,w-.06,.07,d*.34,.03,{rx:.5});
    if(P.fine)P.rbox('fabric',C.accent,0,.52,-d/2+.2,w-.2,.07,.24,.03,{rx:.5});
  },
  umbrella(P,i,C){
    const r=i.w/2,h=i.h||2.4;P.cyl('stone',C.stoneDark,0,0,0,.22,.25,.08,12);P.cyl('metal',C.steel,0,.08,0,.022,.022,h-.08,8);
    P.cyl('fabric',C.curtain,0,h-.42,0,.03,r,.42,10);P.cyl('fabric',mul(C.curtain,.92),0,h-.5,0,r,r,.08,10);
  },
  pool_ladder(P,i,C){
    for(const sx of[-1,1]){P.cyl('chrome',C.chrome,sx*.25,-.6,.12,.02,.02,1.5,8);P.cyl('chrome',C.chrome,sx*.25,.88-.2,-.08,.02,.02,.4,8,{rx:Math.PI/2});P.cyl('chrome',C.chrome,sx*.25,0,-.28,.02,.02,.9,8);}
    for(let k=0;k<3;k++)P.box('chrome',C.chrome,0,-.2-k*.25,.12,.5,.03,.08);
  },
};
BUILD.armchair=BUILD.sofa;
Object.assign(BUILD,FITOUT_BUILD);

// ----------------------------------------------------- halls and public rooms ----
// A pallet with its goods, from the floor: cartons, a wrapped block, sacks or drums.
function palletGoods(P,C,R,cx,y,cz,w,d,gh,type){
  P.box('wood',C.pallet,cx,y,cz,w,.03,d);
  if(P.fine)for(const s of[-1,0,1])P.box('wood',mul(C.pallet,.82),cx+s*(w/2-.06),y+.03,cz,.1,.08,d);
  else P.box('wood',mul(C.pallet,.82),cx,y+.03,cz,w-.04,.08,d-.04);
  P.box('wood',C.pallet,cx,y+.11,cz,w,.03,d);
  const y0=y+.14,top=Math.max(.2,gh-.14);
  if(type===1||!P.fine){P.box('carton',mix(C.carton,C.film,.55),cx,y0,cz,w-.04,top,d-.04);return;}
  if(type===3&&top>.8){for(const sx of[-1,1])for(const sz of[-1,1])P.cyl('paint',sx*sz>0?C.rackBlue:mul(C.rackBlue,.8),cx+sx*w/4,y0,cz+sz*d/4,Math.min(w,d)/4-.02,Math.min(w,d)/4-.02,.88,10);return;}
  if(type===2){const n=Math.max(1,Math.floor(top/.2));for(let k=0;k<n;k++)for(const s of[-1,1])P.rbox('fabric',mul(C.film,.88-k%2*.06),cx+s*w/4,y0+k*.2,cz,w/2-.03,.19,d-.08,.06);return;}
  const n=Math.max(1,Math.floor(top/.4));
  for(let k=0;k<n;k++)for(const sx of[-1,1])for(const sz of[-1,1])P.box('carton',mul(C.carton,.9+R()*.14),cx+sx*w/4,y0+k*.4,cz+sz*d/4,w/2-.03,.39,d/2-.03);
}
function wheel(P,C,x,y,z,r,t){P.cyl('fabric',C.tire,x,y-t/2,z,r,r,t,12,{rz:Math.PI/2});}
Object.assign(BUILD,{
  // a pendant high-bay lamp under a hall's roof; at night a wide pool of light on the floor
  highbay(P,i,C){
    const y=i.y,lens=i.cool?C.cool:C.lightOff;
    P.cyl('metal',C.black,0,y+.25,0,.006,.006,i.rod??.3,4);P.cyl('metal',C.steelDark,0,y,0,.1,.3,.25,14);
    P.cyl('glow',lens,0,y-.012,0,.27,.27,.014,14);P.glow(0,0,4.6,i.cool?[.3,.36,.42]:[.42,.38,.3]);
  },
  forklift(P,i,C){
    const body=C.forklift;
    P.rbox('paint',body,0,.12,-.55,1.1,.56,1.5,.06);P.rbox('paint',C.steelDark,0,.12,-1.13,1.1,.78,.34,.08);
    P.rbox('fabric',C.black,0,.68,-.7,.5,.12,.46,.04);P.rbox('fabric',C.black,0,.8,-.92,.5,.42,.08,.03);
    P.cyl('metal',C.black,0,.68,-.25,.02,.02,.4,6,{rx:-.35});P.cyl('metal',C.black,0,1.04,-.32,.15,.15,.03,12,{rx:-1.2});
    for(const sx of[-1,1]){P.box('metal',C.black,sx*.5,.68,-1.05,.05,1.4,.05);P.box('metal',C.black,sx*.5,.68,.08,.05,1.4,.05);P.box('metal',C.black,sx*.5,2.06,-.48,.05,.05,1.2);
      P.box('metal',C.steelDark,sx*.32,.06,.28,.08,2.15,.1);P.box('metal',C.steelDark,sx*.24,.07,.84,.12,.05,1);
      wheel(P,C,sx*.5,.27,.05,.27,.22);wheel(P,C,sx*.48,.21,-1.02,.21,.18);}
    for(const z of[-1.05,-.48,.08])P.box('metal',C.black,0,2.06,z,1.04,.05,.05);
    P.box('metal',C.black,0,.12,.36,.78,.55,.06);P.cyl('glow',C.beam,0,2.11,-.92,.045,.045,.07,8);
  },
  pallet_load(P,i,C,R){palletGoods(P,C,R,0,0,0,i.w,i.d,i.h||1.2,i.load|0);},
  pallet_jack(P,i,C){
    for(const sx of[-1,1])P.box('metal',C.steelDark,sx*.17,.02,.12,.16,.07,1.15);
    P.rbox('paint',C.hazard,0,.04,-.6,.52,.32,.26,.03);P.cyl('metal',C.black,0,.34,-.72,.016,.016,.95,6,{rx:-.3});
    P.box('metal',C.black,0,1.22,-.86,.34,.04,.04);wheel(P,C,0,.1,-.62,.1,.12);
  },
  // racking: blue uprights at every bay, orange beams at every level, loads on the floor and
  // the beams with gaps; a double run is two rows back to back with a flue between
  rack_run(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||8,lv=i.levels||4,bay=i.bay||2.7,n=Math.max(1,Math.round(w/bay)),bw=w/n,step=(h-.25)/lv;
    const rows=i.double?[-d/4-.05,d/4+.05]:[0],dd=i.double?(d-.2)/2:d;
    for(const zc of rows){
      for(let k=0;k<=n;k++)for(const s of[-1,1])P.box('paint',C.rackBlue,-w/2+k*bw,0,zc+s*(dd/2-.04),.08,h,.08);
      for(let L=1;L<=lv;L++)for(const s of[-1,1])P.box('paint',C.beam,0,L*step-.1,zc+s*(dd/2-.04),w,.1,.05);
      for(let k=0;k<n;k++)for(let L=0;L<lv;L++){
        if(R()>.82)continue;const y=L?L*step:0,gh=Math.min(step-.22,1.35)*(.75+R()*.25);
        const cx=-w/2+(k+.5)*bw;
        if(P.fine){for(const s of[-1,1])palletGoods(P,C,R,cx+s*bw/4,y,zc,bw/2-.12,dd-.1,gh,R()<.6?1:0);}
        else P.box('carton',mix(C.carton,C.film,.5),cx,y,zc,bw-.22,gh,dd-.1);
      }
    }
  },
  shelf_run(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||2.4,lv=i.levels||5,bay=i.bay||1.2,n=Math.max(1,Math.round(w/bay)),bw=w/n,step=(h-.1)/lv;
    const rows=i.double?[-d/4-.05,d/4+.05]:[0],dd=i.double?(d-.2)/2:d;
    for(const zc of rows){
      for(let k=0;k<=n;k++)for(const s of[-1,1])P.box('metal',C.steelDark,-w/2+k*bw,0,zc+s*(dd/2-.02),.04,h,.04);
      for(let L=0;L<lv;L++)P.box('metal',C.steel,0,.08+L*step,zc,w,.025,dd);
      for(let k=0;k<n;k++)for(let L=0;L<lv;L++){if(R()>.7)continue;const bwid=bw*(.35+R()*.5);
        P.box('carton',mul(C.carton,.88+R()*.16),-w/2+(k+.5)*bw+(R()-.5)*(bw-bwid)*.8,.105+L*step,zc,bwid,Math.min(step-.08,.18+R()*.22),dd-.06);}
    }
  },
  pick_cart(P,i,C,R){
    const w=i.w,d=i.d;for(const sx of[-1,1])for(const sz of[-1,1]){P.box('metal',C.steelDark,sx*(w/2-.03),.12,sz*(d/2-.03),.03,.9,.03);P.cyl('fabric',C.tire,sx*(w/2-.06),0,sz*(d/2-.08),.05,.05,.1,8);}
    for(const y of[.18,.6,.98])P.box('metal',C.steel,0,y,0,w,.03,d);P.box('metal',C.hazard,0,1.02,-d/2-.02,w,.03,.03);
    for(let k=0;k<3;k++)P.box('carton',mul(C.carton,.9+R()*.15),(R()-.5)*.2,.21+(k%2)*.42,(k-1)*.3,.34,.22,.28);
  },
  packing_table(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.9;legs(P,'metal',C.steelDark,w,d,h-.04,.05,.04);P.box('wood',mix(C.wood,C.white,.4),0,h-.04,0,w,.04,d);
    P.box('metal',C.steelDark,0,.2,0,w-.1,.02,d-.1);for(const sx of[-1,1])P.box('metal',C.steelDark,sx*(w/2-.05),h,-d/2+.06,.04,.6,.04);
    P.box('metal',C.steel,0,h+.55,-d/2+.12,w,.025,.25);P.box('screen',C.black,-w/4,h+.02,-d/2+.2,.5,.32,.02);
    if(!i.inspect)P.box('paint',C.white,w/2-.25,h,-d/2+.22,.28,.16,.3);
    for(let k=0;k<2;k++)P.box('carton',mul(C.carton,.9+R()*.12),-w/2+.3+k*.4,h,.1,.32,.22+k*.06,.3);
    P.box('carton',mul(C.carton,.95),0,.22,0,w*.6,.3,d*.6);
  },
  sort_table(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||.85;legs(P,'metal',C.steelDark,w,d,h-.05,.05,.05);P.box('metal',C.steel,0,h-.05,0,w,.05,d);
    for(const s of[-1,1])P.box('metal',C.steelDark,0,h,s*(d/2-.02),w,.12,.03);
    for(let k=0;k<4;k++)P.box('carton',mul(C.carton,.88+R()*.18),-w/2+.35+k*.5,h,(R()-.5)*.3,.3,.15+R()*.15,.3);
  },
  roll_cage(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||1.7;
    for(const sx of[-1,1])for(const sz of[-1,1])P.box('metal',C.steel,sx*(w/2-.02),.1,sz*(d/2-.02),.03,h-.1,.03);
    for(const y of[.1,.75])P.box('metal',C.steel,0,y,0,w,.03,d);for(const sx of[-1,1])P.box('metal',C.steel,sx*(w/2-.02),.4,0,.01,h-.5,d-.04);
    P.box('metal',C.steel,0,.4,-d/2+.02,w-.04,h-.5,.01);
    for(let k=0;k<2;k++)if(R()<.8)P.box('carton',mul(C.carton,.9+R()*.12),0,.13+k*.65,0,w-.12,.4+R()*.15,d-.12);
  },
  charger(P,i,C){
    const w=i.w,d=i.d;P.box('paint',C.film,0,.5,0,w,.8,d);P.box('screen',C.screen,0,1.1,d/2+.002,.2,.1,.004);P.box('glow',[.2,.8,.35],w/2-.1,1.18,d/2+.004,.04,.04,.004);
    P.cyl('fabric',C.black,w/2-.08,.1,d/2+.05,.02,.02,.42,6);
  },
  workbench(P,i,C){
    const w=i.w,d=i.d,h=i.h||.95;legs(P,'metal',C.steelDark,w,d,h-.05,.04,.05);P.box('wood',C.wood,0,h-.05,0,w,.05,d);P.box('metal',C.steelDark,0,.18,0,w-.08,.02,d-.08);
    P.box('paint',C.film,0,h,-d/2+.02,w,.9,.02);P.box('metal',C.steelDark,w/2-.3,h,.1,.18,.12,.2);
    for(let k=0;k<5;k++)P.box('metal',C.black,-w/2+.3+k*.25,h+.35,-d/2+.04,.03,.2,.02);
  },
  strip_curtain(P,i,C){
    const w=i.w,h=i.h||2.1,n=Math.max(2,Math.ceil(w/.2));P.box('metal',C.steel,0,h,.02,w+.2,.05,.04);
    for(let k=0;k<n;k++)P.box('glass',C.cool,-w/2+(k+.5)*w/n,.02,.04+(k%2)*.01,w/n+.04,h-.02,.006);
  },
  reception_desk(P,i,C){
    const w=i.w,d=i.d,h=i.h||1.1;
    P.rbox('wood',C.wood,0,0,d/2-.06,w,h,.12,.01);P.box('fabric',C.accentSoft,0,.22,d/2+.002,w-.3,.55,.006);
    P.box('stone',C.stone,0,h,d/2-.1,w+.04,.035,.28);for(const sx of[-1,1])P.box('wood',C.woodDark,sx*(w/2-.02),0,0,.04,h,d);
    P.box('wood',C.wood,0,.72,-.06,w-.06,.04,d-.16);
    P.box('metal',C.black,-w/4,.76,.12,.2,.012,.14);P.box('metal',C.black,-w/4,.76,.14,.03,.12,.02);P.box('screen',C.black,-w/4,.86,.12,.56,.34,.02);
    P.box('screen',C.screen,-w/4,.875,.109,.54,.316,.003);
    if(P.fine)vase(P,C,w/2-.25,h+.035,d/2-.1,()=>.5);
  },
  seat_row(P,i,C){
    const w=i.w,d=i.d,n=i.seats||Math.max(2,Math.floor(w/.58)),sw=w/n;
    P.box('metal',C.black,0,.36,-.05,w,.05,.06);for(const sx of[-1,1])P.box('metal',C.black,sx*(w/2-.12),0,-.05,.05,.38,.5);
    for(let k=0;k<n;k++){const x=-w/2+sw*(k+.5);P.rbox('fabric',C.accentSoft,x,.41,.04,sw-.06,.07,.46,.02);P.rbox('fabric',C.accentSoft,x,.47,-.2,sw-.06,.42,.05,.02,{rx:-.12});}
  },
  school_desk(P,i,C){
    const d=i.d,zd=d/2-.25;legs(P,'metal',C.black,.66,.46,.7,.03,.025);
    P.box('metal',C.black,0,0,zd,.03,.01,.01);P.box('wood',mix(C.wood,C.white,.35),0,.7,zd,.68,.03,.48);P.box('metal',C.black,0,.56,zd,.6,.02,.38);
    chairAt(P,C,0,-d/2+.24,0,C.accentSoft);
  },
  whiteboard(P,i,C){
    const w=i.w,h=i.h,y0=i.y-h/2;P.box('metal',C.steel,0,y0,.012,w,h,.024);P.box('paint',C.white,0,y0+.02,.025,w-.04,h-.04,.004);P.box('metal',C.steel,0,y0-.04,.05,w*.6,.03,.07);
  },
  table_set(P,i,C){
    const w=i.w,d=i.d,h=i.h||.75;legs(P,'wood',C.woodDark,w,d,h-.04,.06,.045);P.rbox('wood',C.wood,0,h-.04,0,w,.04,d,.012);
    if(i.square){for(const[x,z,ry]of[[0,d/2+.3,Math.PI],[0,-d/2-.3,0],[w/2+.3,0,-Math.PI/2],[-w/2-.3,0,Math.PI/2]])chairAt(P,C,x,z,ry,C.accentSoft);return;}
    const n=Math.max(1,Math.floor(w/.7));for(let k=0;k<n;k++){const x=(k-(n-1)/2)*(w/n);chairAt(P,C,x,d/2+.3,Math.PI,C.accentSoft);chairAt(P,C,x,-d/2-.3,0,C.accentSoft);}
  },
  lab_bench(P,i,C){
    const w=i.w,d=i.d,h=i.h||.92;P.box('paint',C.shade,0,0,-.02,w-.02,.1,d-.08);P.box('paint',C.cabinet,0,.1,0,w,h-.14,d-.02);fronts(P,C,-w/2,w/2,.11,h-.16,d/2-.008,.6,'top');
    P.box('stone',C.epoxy,0,h-.04,0,w+.02,.04,d+.02);P.box('wood',C.wood,0,h+.5,-d/2+.14,w,.03,.26);
    if(i.sink){P.box('metal',mul(C.steel,.55),-w/2+.6,h-.005,.02,.5,.012,.36);tap(P,C,-w/2+.6,h,-d/2+.08);}
  },
  lab_island(P,i,C){
    const w=i.w,d=i.d,h=i.h||.92;P.box('paint',C.cabinet,0,.1,0,w,h-.14,d-.02);P.box('paint',C.shade,0,0,0,w-.04,.1,d-.1);P.box('stone',C.epoxy,0,h-.04,0,w+.02,.04,d+.02);
    P.box('metal',C.steel,0,h,0,w-.4,.24,.1);for(const s of[-1,1])P.cyl('metal',C.steel,s*w/4,h+.24,0,.012,.012,.12,6);
    const n=Math.max(1,Math.floor(w/.6));for(let k=0;k<n;k++)for(const s of[-1,1]){const x=(k-(n-1)/2)*(w/n),z=s*(d/2+.32);P.cyl('metal',C.black,x,0,z,.02,.02,.62,6);P.cyl('wood',C.woodDark,x,.62,z,.17,.17,.04,12);}
  },
  // a wudu bench: a row of taps over a floor channel, a low stone seat before each
  wudu_row(P,i,C){
    const w=i.w,d=i.d,n=i.taps||Math.max(2,Math.floor(w/.8)),z0=-d/2,sz=Math.min(.78,d-.18);
    P.box('ceramic',C.ceramic,0,0,z0+.015,w,1.3,.03);P.box('stone',C.stoneDark,0,0,z0+.25,w,.05,.42);P.box('stone',C.stone,0,.05,z0+.48,w,.06,.06);
    for(let k=0;k<n;k++){const x=-w/2+(k+.5)*w/n;tap(P,C,x,.72,z0+.05);P.cyl('stone',C.stone,x,0,z0+sz,.15,.17,.38,12);}
  },
  shoe_rack(P,i,C,R){
    const w=i.w,d=i.d,h=i.h||1.2;P.box('wood',C.wood,0,0,0,w,h,d);const rows=4,cols=3;
    for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){const x=-w/2+(c+.5)*w/cols,y=.05+r*(h-.08)/rows;P.box('paint',C.shade,x,y,d/2-.004,w/cols-.05,(h-.08)/rows-.05,.01);
      if(P.fine&&R()<.6)P.rbox('fabric',C.cloth(),x,y,d/2-.06,w/cols-.12,.09,.18,.03);}
  },
  cubicles(P,i,C){
    const w=i.w,d=i.d,n=i.n||Math.max(1,Math.round(w/.95)),cw=w/n,h=1.9;
    for(let k=0;k<=n;k++)P.box('paint',C.partition,-w/2+k*cw,.15,0,.03,h,d-.06);
    for(let k=0;k<n;k++){const xc=-w/2+(k+.5)*cw;P.box('wood',C.wood,xc,.15,d/2-.03,cw-.08,h,.03);P.box('metal',C.chrome,xc+cw/2-.14,1,d/2,.03,.12,.02);
      P.rbox('ceramic',C.ceramic,xc,0,-d/2+.42,.36,.4,.52,.11);P.rbox('ceramic',C.ceramic,xc,.36,-d/2+.09,.38,.42,.17,.03);}
    for(let k=0;k<=n;k++)P.box('paint',mul(C.partition,.9),-w/2+k*cw,.15,d/2-.03,.06,h,.04);
    P.box('metal',C.steel,0,h+.15,d/2-.03,w,.04,.05);
  },
  car(P,i,C){
    const col=rgb(COMMON.cars[(i.tone|0)%COMMON.cars.length]);
    P.rbox('paint',col,0,.25,0,1.8,.62,4.5,.18);P.rbox('screen',mix(C.screen,C.glass,.25),0,.84,-.2,1.6,.52,2.3,.2);P.rbox('paint',col,0,1.32,-.25,1.5,.06,1.8,.03);
    for(const sx of[-1,1])for(const sz of[-1,1])wheel(P,C,sx*.84,.33,sz*1.45,.33,.24);
    for(const sx of[-1,1]){P.box('glow',C.lightOff,sx*.6,.62,2.24,.32,.08,.04);P.box('paint',C.hazard,sx*.6,.66,-2.26,.32,.08,.04);}
  },
  treadmill(P,i,C){
    const d=i.d;P.rbox('fabric',C.black,0,.04,.12,.76,.18,d-.3,.04);P.box('fabric',mul(C.tire,1.4),0,.22,.12,.56,.01,d-.4);
    for(const sx of[-1,1]){P.box('metal',C.steelDark,sx*.33,.1,-d/2+.2,.05,1.15,.05);P.box('metal',C.steel,sx*.36,.95,-d/2+.45,.04,.04,.5);}
    P.rbox('paint',C.black,0,1.2,-d/2+.2,.72,.12,.3,.03,{rx:-.5});
  },
  dumbbell_rack(P,i,C){
    const w=i.w,d=i.d;for(const sx of[-1,1])P.box('metal',C.black,sx*(w/2-.04),0,0,.06,.8,d-.1);
    for(const[y,z]of[[.35,.08],[.7,-.08]]){P.box('metal',C.black,0,y,z,w,.04,.22);for(let k=0;k<6;k++){const x=-w/2+.15+k*(w-.3)/5;for(const s of[-1,1])P.cyl('metal',C.black,x,y+.09,z+s*.09,.06,.06,.06,10,{rx:Math.PI/2});P.cyl('chrome',C.chrome,x,y+.09-.1,z,.016,.016,.2,6,{rx:Math.PI/2});}}
  },
  play_set(P,i,C){
    const w=i.w,d=i.d;P.rbox('fabric',C.toys[0],-w/4,0,-d/4,w/2-.05,.6,d/2-.05,.08);P.rbox('fabric',C.toys[1],w/4,0,-d/4,w/2-.05,.4,d/2-.05,.08);
    P.rbox('fabric',C.toys[2],-w/4,.6,-d/4,w/2-.1,.5,d/2-.1,.08);P.box('paint',C.toys[3],w/4,.05,d/4,.5,.04,d/2,{rx:-.55});
  },
  server_rack(P,i,C){
    const w=i.w,d=i.d,h=i.h||2.1;P.box('metal',C.black,0,0,0,w,h,d);P.box('metal',mul(C.black,1.6),0,.06,d/2+.002,w-.06,h-.12,.004);
    if(P.fine)for(let k=0;k<8;k++)P.box('glow',k%3?[.2,.8,.4]:[.9,.6,.2],-w/2+.1,.3+k*.2,d/2+.006,.02,.02,.004);
  },
  locker(P,i,C){
    const w=i.w,d=i.d,h=i.h||1.9;P.box('paint',C.locker,0,.08,0,w,h-.08,d);P.box('paint',C.shade,0,0,0,w-.04,.08,d-.06);
    for(let c=1;c<3;c++)P.box('paint',mul(C.locker,.7),-w/2+c*w/3,.1,d/2+.001,.006,h-.12,.004);P.box('paint',mul(C.locker,.7),0,.08+(h-.08)/2,d/2+.001,w-.02,.006,.004);
    for(let c=0;c<3;c++)for(const y of[.6,1.5])P.box('metal',C.black,-w/2+(c+.8)*w/3,y,d/2+.01,.012,.1,.012);
  },
});

// -------------------------------------------------------------- materials ----
// Patterned surfaces and the metres one repeat covers; the bump is a height in the same image.
const TONES={cloth:['cloth',.3,1.1],fabric:['cloth',.3,1.1],rug:['cloth',.22,2],wood:['wood',1.1,.7],stone:['stone',1.6,0],floor:['stone',2.4,0],carton:['carton',1,.8]};
const WEAVES=['field','calm','border','quiet','sadu'];
const repeated=(texture,metres)=>{const t=texture.clone();t.repeat.set(1/metres,1/metres);t.needsUpdate=true;return t;};
// Light added to the picture. Drawn straight to the screen it is added after the camera's curve; in the
// samples of a resting view (realism.mjs createAccumulator) before it, where the same amount is lost on a
// white ceiling: there it is lifted, so the hidden light round a ceiling looks the same moving and at rest.
const WASH={day:.3,lift:'#include <opaque_fragment>\n#ifndef TONE_MAPPING\ngl_FragColor.rgb*=4.0;\n#endif'};
const liftWash=shader=>{shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',WASH.lift);};
function makeMaterials(clippingPlanes,scheme){
  const clip=clippingPlanes?{clippingPlanes,clipShadows:true}:{};
  const std=o=>new THREE.MeshStandardMaterial({vertexColors:true,metalness:0,...clip,...o});
  const m={
    cloth:std({roughness:.96,side:THREE.DoubleSide}),fabric:std({roughness:.96}),rug:std({roughness:1}),wood:std({roughness:.6}),paint:std({roughness:.52}),leaf:std({roughness:.7,side:THREE.DoubleSide}),
    stone:std({roughness:.32}),ceramic:std({roughness:.18}),metal:std({roughness:.42,metalness:.55}),chrome:std({roughness:.2,metalness:.7}),
    screen:std({roughness:.14,metalness:.15}),mirror:std({roughness:.12,metalness:.18}),
    glass:std({roughness:.06,transparent:true,opacity:.24,depthWrite:false}),
    floor:std({roughness:.3}),ceil:std({roughness:.9,emissive:0xf2ede4,emissiveIntensity:.5}),
    carton:std({roughness:.88}),brass:std({roughness:.3,metalness:.82}),
    sheer:std({roughness:.95,transparent:true,opacity:.55,depthWrite:false,side:THREE.DoubleSide}),
    glow:new THREE.MeshBasicMaterial({vertexColors:true,...clip}),
    wash:new THREE.MeshBasicMaterial({vertexColors:true,transparent:true,opacity:WASH.day,depthWrite:false,side:THREE.DoubleSide,blending:THREE.AdditiveBlending,...clip}),
    pool:new THREE.MeshBasicMaterial({vertexColors:true,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending,...clip}),
  };
  m.wash.onBeforeCompile=liftWash;
  for(const[key,[name,metres,bump]]of Object.entries(TONES)){
    const tone=tonePattern(name);if(!tone)continue;
    m[key].map=repeated(tone.map,metres);if(bump){m[key].bumpMap=repeated(tone.bumpMap,metres);m[key].bumpScale=bump;}
  }
  for(const name of WEAVES){
    const map=wovenPattern(name,scheme.name,scheme.ink);if(!map)continue;
    m[name]=std({roughness:1});m[name].map=name==='sadu'?repeated(map,.5):map;
    if(name==='sadu')m[name].map.repeat.set(1/.42,1/.42);
  }
  for(const[key,mat]of Object.entries(m)){mat.name='PQ_STAGING_'+key;mat.userData.presentationOnly=true;}
  return m;
}

// ------------------------------------------------------------------ pieces ----
// Pieces whose long side may be turned to lie along their item's (a table has no front).
const TURNABLE=new Set(['coffee_long','coffee_round','side_table']);
const HANGS={pendant:()=>PENDANT_LOW,chandelier:item=>(item.y||3)-.95};
const PENDANT_LOW=1.55;   // the bottom of a hung shade over a table, as the drawn one (1.62) less its rim
let _pm,_ps,_pt;   // made with the first piece placed, as the pen's scratch values are
// Places `piece` for `item` with pen P; returns the piece's height there, or null (nothing placed).
function placePiece(P,item,C,piece,record){
  if(!_pm){_pm=new THREE.Matrix4();_ps=new THREE.Matrix4();_pt=new THREE.Matrix4();}
  const name=piece.name;
  if(name==='pendant'){
    const top=item.y,n=pendantGlobes(item),h=piece.size[1];
    if(!(top>PENDANT_LOW+h))return null;
    for(let k=0;k<n;k++){
      const x=(k-(n-1)/2)*(item.w/2.2);
      record(_pm.copy(P.base).multiply(_pt.makeTranslation(x,PENDANT_LOW,0)));
      P.cyl('metal',C.black,x,PENDANT_LOW+h,0,.004,.004,top-PENDANT_LOW-h,4);
    }
    P.cyl('metal',C.black,0,top-.02,0,.06,.06,.02,8);P.glow(0,0,1.5,[.6,.46,.27],.8);
    return h;
  }
  let size=piece.size,turn=false;
  if(TURNABLE.has(name)&&(size[2]>size[0])!==(item.d>item.w)){size=[size[2],size[1],size[0]];turn=true;}
  const s=name.startsWith('plant')?plantScale(size,item.w,item.d,item.h):fitScale(size,item.w,item.d,{h:item.h,tall:TALL[name]});
  if(!s.every(v=>v>0&&Number.isFinite(v)))return null;
  _pm.copy(P.base);
  if(turn)_pm.multiply(_pt.makeRotationY(Math.PI/2)).multiply(_ps.makeScale(s[2],s[1],s[0]));
  else _pm.multiply(_ps.makeScale(s[0],s[1],s[2]));
  record(_pm);
  const h=size[1]*s[1];
  if(item.kind==='nightstand'&&item.lamp)tableLamp(P,C,0,h,-.02);
  return h;
}

// ------------------------------------------------------------------ build ----
// plan: the result of stageBuilding() — {rooms:[{room:{id,level,x,y,z,w,d,h},items}], site}.
// Returns the group to add to a scene (never to the model), one child group per storey:
//   group.children[n].userData.floor === 'F<level index>'  (the site's is 'SITE')
//   meshes with userData.ceiling hang from the ceiling (hide them when the ceiling is cut away)
// models: optional Map of real pieces (furniture-models.mjs furnitureFor); the kinds drawn are those
// within the set's triangle budget at its detail (piecesByStorey), whatever the Map holds.
export function createStaging(plan,{seed=1,detail=1,clippingPlanes=null,name='PQ_STAGING',scheme:schemeName='warm',models=null}={}){
  const mark=o=>{o.userData.presentationOnly=true;o.userData.presentation_context=true;o.userData.staging=true;return o;};
  const scheme=SCHEMES.find(s=>s.name===schemeName)||SCHEMES[0],materials=makeMaterials(clippingPlanes,scheme),group=mark(new THREE.Group());group.name=name;
  const colliders=[],hanging=[],levels=new Map();
  const stats={items:0,triangles:0,meshes:0,skipped:{},pieces:0};
  const chosen=piecesByStorey(plan,Object.fromEntries([...models||[]].map(([n,p])=>[n,p.triangles])),detail);
  const usePieces=chosen.all.size>0,placed=new Map(),pieceMaterials=new Map(),glowing=[];
  const colours=rng=>{const C=palette(scheme,rng);C.shade=mul(C.paint,.42);C.office=rgb('#3a3d42');C.woven=!!materials.sadu;return C;};
  const levelGroup=(key,elevation,own=detail)=>{
    let l=levels.get(key);
    if(!l){const g=mark(new THREE.Group());g.name=`${name}|${key}`;g.userData.floor=key;g.userData.elevation=elevation;l={group:g,floor:new Batch(),ceiling:new Batch()};
      l.pf=new Pen(l.floor,own);l.pc=new Pen(l.ceiling,own);levels.set(key,l);}
    return l;
  };
  // a real piece in an item's place where one was given for its kind; else its drawn shape
  const piece=(P,item,C,key,kinds)=>{
    if(!usePieces)return false;
    const want=modelFor(item),found=want&&kinds.has(want)&&models.get(want);
    if(!found)return false;
    const at=`${key}|${item.ceiling?1:0}|${found.name}`;
    const h=placePiece(P,item,C,found,m=>{let e=placed.get(at);if(!e){e={key,ceiling:!!item.ceiling,piece:found,matrices:[]};placed.set(at,e);}e.matrices.push(m.clone());});
    if(h===null)return false;
    stats.items++;stats.pieces++;return true;
  };
  const draw=(P,item,C,rng)=>{
    const fn=BUILD[item.kind];
    if(!fn){stats.skipped[item.kind]=(stats.skipped[item.kind]||0)+1;return false;}
    fn(P,item,C,rng);stats.items++;return true;
  };
  for(const entry of plan?.rooms||[]){
    const room=entry.room,l=levelGroup('F'+room.level,room.y,room.level===chosen.near?1:detail),kinds=chosen.on(room.level),rng=seeded(seedOf(room.id)^(seed>>>0)),C=colours(rng);
    // the room's floor holds its pools of lamp light
    l.pf.clip=l.pc.clip=[room.x,room.z,room.w,room.d].every(Number.isFinite)?[room.x,room.z,room.x+room.w,room.z+room.d]:null;
    for(const item of entry.items){
      const P=item.ceiling?l.pc:l.pf;P.at(room.x+item.x,room.y,room.z+item.z,item.rot||0);
      if(!piece(P,item,C,'F'+room.level,kinds)&&!draw(P,item,C,rng))continue;
      if(!item.soft&&!item.wall&&!item.ceiling&&item.w&&item.d){
        const [x0,z0,x1,z1]=footprint(item);
        colliders.push({floor:'F'+room.level,kind:item.kind,rot:item.rot||0,minX:room.x+x0,maxX:room.x+x1,minZ:room.z+z0,maxZ:room.z+z1,minY:room.y,maxY:room.y+(item.h||1)});
      }
      // a lamp that hangs into the room: nobody walks into it, but a camera sees it
      const low=HANGS[item.kind];
      if(low){const half=Math.max(item.w||.4,.4)/2+.1,y=low(item);hanging.push({floor:'F'+room.level,kind:item.kind,hang:true,minX:room.x+item.x-half,maxX:room.x+item.x+half,minZ:room.z+item.z-half,maxZ:room.z+item.z+half,minY:room.y+y,maxY:room.y+y+.55});}
    }
  }
  if(plan?.site?.length){
    const l=levelGroup('SITE',0),rng=seeded(seedOf('site')^(seed>>>0)),C=colours(rng);
    for(const item of plan.site){l.pf.at(item.x,item.y??.06,item.z,item.rot||0);draw(l.pf,item,C,rng);}
  }
  for(const[key,l]of levels){
    for(const mesh of l.floor.meshes(materials,`${name}|${key}`,mark))l.group.add(mesh);
    for(const mesh of l.ceiling.meshes(materials,`${name}|${key}|CEILING`,mark)){mesh.userData.ceiling=true;l.group.add(mesh);}
    for(const e of placed.values()){
      if(e.key!==key)continue;
      for(const [k,part] of e.piece.parts.entries()){
        const mesh=new THREE.InstancedMesh(part.geometry,pieceMaterial(part.material,e.piece.name),e.matrices.length);
        e.matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.instanceMatrix.needsUpdate=true;
        mesh.computeBoundingBox();mesh.computeBoundingSphere();
        mesh.name=`${name}|${key}|PIECE|${e.piece.name}|${k}`;mesh.castShadow=mesh.receiveShadow=true;
        mark(mesh);mesh.userData.surface='piece';mesh.userData.piece=e.piece.name;if(e.ceiling)mesh.userData.ceiling=true;
        mesh.userData.triangles=e.matrices.length*(part.geometry.index?part.geometry.index.count:part.geometry.attributes.position.count)/3;
        l.group.add(mesh);
      }
    }
    for(const mesh of l.group.children){stats.triangles+=mesh.userData.triangles;stats.meshes++;}
    group.add(l.group);l.floor=l.ceiling=l.pf=l.pc=null;
  }
  // each staging has its own copies of a piece's materials (its clipping planes, its night);
  // the textures and the geometry belong to the loaded piece and are never disposed here
  function pieceMaterial(source,pieceName){
    if(Array.isArray(source))return source.map(m=>pieceMaterial(m,pieceName));
    let m=pieceMaterials.get(source);
    if(!m){
      m=source.clone();if(clippingPlanes){m.clippingPlanes=clippingPlanes;m.clipShadows=true;}
      m.name='PQ_STAGING_PIECE_'+pieceName;m.userData.presentationOnly=true;
      if(pieceName==='pendant'&&m.isMeshStandardMaterial){m.emissive=new THREE.Color(1,.86,.62);m.emissiveMap=m.map||null;m.emissiveIntensity=0;glowing.push(m);}
      pieceMaterials.set(source,m);
    }
    return m;
  }
  const lightOff=rgb(COMMON.lightOff),lightOn=rgb(COMMON.light);
  let night=0,pools=false;const kits=[];
  const api={
    version:STAGING_VERSION,group,materials,colliders,hanging,stats,scheme:scheme.name,
    bedNote:plan?.rooms?.some(r=>r.bedShortfall)?
      'تعذّر عرض كل أسرّة الأبناء مع إبقاء الممرات مفتوحة. راجع أبعاد الغرف ومواقع الأبواب.':'',
    // Joins a kit of its own meshes and materials (render/warehouse-kit.mjs) to the show, storey by storey.
    join(kit){
      for(const[key,meshes]of kit.levels){
        const l=levelGroup(key,0);if(!l.group.parent)group.add(l.group);
        for(const mesh of meshes){mark(mesh);l.group.add(mesh);stats.meshes++;stats.triangles+=mesh.userData.triangles||0;}
      }
      stats.kits=(stats.kits||0)+1;kits.push(kit);
    },
    floors:()=>[...levels.keys()],
    // 0 = day, 1 = night: lamps and downlights glow and throw a pool of light on the floor.
    setNight(t){
      night=Math.min(1,Math.max(0,+t||0));
      // glow colours are stored "off"; the material's own colour lifts them to "on"
      const k=1+night*(lightOn[0]/lightOff[0]-1)*1.2;materials.glow.color.setRGB(k,k*(1-night*.04),k*(1-night*.14));
      materials.pool.opacity=night*.34;pools=night>.02;materials.wash.opacity=WASH.day+(1-WASH.day)*night;
      for(const m of glowing)m.emissiveIntensity=night*.9;
      group.traverse(o=>{if(o.isMesh&&o.userData.surface==='pool')o.visible=pools&&o.userData.shown!==false;});
      return night;
    },
    night:()=>night,
    dispose(){
      for(const kit of kits)kit.dispose();
      group.traverse(o=>{if(!o.isMesh)return;if(o.isInstancedMesh)o.dispose();if(!o.geometry.userData.sharedFurniture)o.geometry.dispose();});
      for(const mat of Object.values(materials)){if(TONES[mat.name.slice(11)]||mat.name==='PQ_STAGING_sadu'){mat.map?.dispose();mat.bumpMap?.dispose();}mat.dispose();}for(const mat of pieceMaterials.values())mat.dispose();pieceMaterials.clear();
      group.removeFromParent();group.clear();levels.clear();colliders.length=hanging.length=0;
    },
  };
  return api;
}

// Paint only the upward faces already present at the recorded footprints.
// One slab strip can run through a bedroom, the deck and a pool. Changing
// the strip's material wholesale would recolour all three. Neither the
// geometry, spatial identity nor the approved file is modified.

// A villa with its pool drawn as a room has a garden behind the floor
// outline. Keep both ends of the wall in the cutaway on a phone.
export function fitPoolPlot(box,site){
  const {w,d,boundary_wall_h:h}=site||{};
  if(!site?.boundary_wall||![w,d,h].every(n=>Number.isFinite(n)&&n>0))return;
  const size=box.getSize(new THREE.Vector3());
  if(w>size.x*2||d>size.z*2||h>6)return; // no framing by a distant plot outlier
  box.expandByPoint(new THREE.Vector3(0,0,0));box.expandByPoint(new THREE.Vector3(w,h,d));
}

const surfaceShader=`
  vec3 acsUp = normalize(mat3(viewMatrix)*vec3(0.,1.,0.));
  vec2 acsPoint = vAcsFinish.xz;
  float acsPixel = max(.001,max(length(dFdx(acsPoint)),length(dFdy(acsPoint))));
  if(dot(normal,acsUp)>.72){
    for(int i=0;i<ACS_OPEN_COUNT;i++){
      vec4 rect=acsOpenRect[i];
      vec2 p=acsPoint-rect.xy;
      float y=vAcsFinish.y-acsOpenLevel[i].x;
      // Slab top, the existing 12 mm zone outline and its 17 mm label.
      if(y < -.001 || y > .018 || any(lessThan(p,vec2(0.))) || any(greaterThan(p,rect.zw))) continue;
      if(acsOpenLevel[i].y > .5){
        vec2 edge=min(p,rect.zw-p);
        float rim=smoothstep(0.,.38,min(edge.x,edge.y));
        float wave=sin(18.*p.y+sin(7.*p.x))*.35+sin(9.*p.y-3.*p.x)*.65;
        float ripple=wave*(1.-smoothstep(.05,.28,acsPixel));
        diffuseColor.rgb=mix(vec3(.18,.57,.57),vec3(.016,.23,.31),rim)*(1.+.08*ripple);
        normal=normalize(acsUp+mat3(viewMatrix)*vec3(.03*ripple,0.,.025*wave));
        metalnessFactor=0.;roughnessFactor=.21;
      }else{
        vec2 timber=rect.z>rect.w?p:p.yx;
        float strip=floor(timber.y/.16);
        float joint=abs(fract(timber.y/.16+.5)-.5)*.16;
        float grain=sin(2.2*timber.x+sin(4.3*timber.x)+99.*timber.y);
        float fine=1.-smoothstep(.04,.17,acsPixel);
        float shadow=(1.-smoothstep(.001,.003+acsPixel*.3,joint))*.23;
        diffuseColor.rgb=vec3(.41,.225,.116)*(1.+fine*(.045*grain+.065*sin(strip*23.33)-shadow));
        metalnessFactor=0.;roughnessFactor=.74;
      }
    }
  }
`;

function paintMaterial(material,areas){
  // Its own shader change, or the one every standard material has at the time it is drawn: the
  // studio's light (render/room-volume.mjs) is taught to them after the first floors are painted.
  const own=name=>Object.prototype.hasOwnProperty.call(material,name)?material[name]:null;
  const prior=own('onBeforeCompile'),previousKey=own('customProgramCacheKey'),base=Object.getPrototypeOf(material);
  const priorHook=()=>prior||base.onBeforeCompile;
  const rect=areas.map(a=>new THREE.Vector4(...a.rect));
  const level=areas.map(a=>new THREE.Vector2(a.y,a.kind==='pool'?1:0));
  function paint(shader,renderer){
    priorHook().call(this,shader,renderer);
    const vertex='#include <project_vertex>',light='#include <lights_physical_fragment>';
    if(!shader.vertexShader.includes(vertex)||!shader.fragmentShader.includes(light))return;
    const varying='varying vec3 vAcsFinish;\n';
    shader.vertexShader=varying+shader.vertexShader.replace(vertex,
      vertex+'\nvAcsFinish=(modelMatrix*vec4(transformed,1.)).xyz;');
    shader.uniforms.acsOpenRect={value:rect};
    shader.uniforms.acsOpenLevel={value:level};
    shader.fragmentShader=varying+'#define ACS_OPEN_COUNT '+areas.length+'\n'+
      'uniform vec4 acsOpenRect[ACS_OPEN_COUNT]; uniform vec2 acsOpenLevel[ACS_OPEN_COUNT];\n'+
      shader.fragmentShader.replace(light,surfaceShader+light);
  }
  material.onBeforeCompile=paint;
  material.customProgramCacheKey=()=>(previousKey?previousKey.call(material):priorHook().toString())+'|acs-open-1-'+areas.length;
  material.needsUpdate=true;
  return ()=>{
    if(material.onBeforeCompile!==paint)return;
    if(prior)material.onBeforeCompile=prior;else delete material.onBeforeCompile;
    if(previousKey)material.customProgramCacheKey=previousKey;else delete material.customProgramCacheKey;
    material.needsUpdate=true;
  };
}

export function showRoomSurfaces(building,meshes,siteKind){
  const areas=openSurfaces(building,{includeCustom:true,siteKind});
  if(!areas.length)return null;
  const ids=new Set(areas.map(a=>a.id)),floor=[];
  for(const mesh of meshes){
    const name=mesh.userData?.acsViewerIdentity?.name||mesh.userData?.acs_approved?.name||mesh.name;
    if(typeof name!=='string')continue;
    // The approved file can contain a site feature that was recorded
    // using a localized name alone. Respect its measured footprint.
    if(/^SITE\|(pool|deck)\|/.test(name)){
      const {min,max}=mesh.userData.acsBox??new THREE.Box3().setFromObject(mesh);
      for(const area of areas)if(area.kind===name.split('|')[1]&&
        surfaceOverlap(area.rect,[min.x,min.z,max.x-min.x,max.z-min.z]))area.inFile=true;
      continue;
    }
    if(!name.startsWith('FLOOR|F0|'))continue;
    const [,,owner,part]=name.split('|');
    if(owner==='slab'&&/^(?:shape_)?\d+$/.test(part)){
      const box=mesh.userData.acsBox??new THREE.Box3().setFromObject(mesh);
      const {min,max}=box;
      const matches=areas.filter(a=>surfaceOverlap(a.rect,[min.x,min.z,max.x-min.x,max.z-min.z]));
      if(!matches.length)continue;
      for(const a of matches)a.y=Math.max(a.y??-Infinity,max.y);
    }else if(!ids.has(owner)||!/^(?:zone[NSEW]|label)$/.test(part))continue;
    floor.push(mesh);
  }
  const recorded=areas.filter(a=>Number.isFinite(a.y)&&!a.inFile);
  // The shader uses two uniform vectors per surface in addition to the
  // standard material and lights. Fall back to the source on dense sheets.
  if(!recorded.length)return null;
  const finish=recorded.filter(a=>!a.custom);
  const basins=recorded.filter(a=>a.kind==='pool');
  const restore=new Map();
  const refresh=()=>{
    if(!finish.length||finish.length>32)return;
    for(const {material} of floor)if(material?.isMeshStandardMaterial&&!restore.has(material))
      restore.set(material,paintMaterial(material,finish));
  };
  refresh();
  return {
    pools:basins.length,
    decks:recorded.filter(a=>a.kind==='deck').length,
    // Only the water face at this level. A tangential step on the deck,
    // a bridge and an upper floor remain available to a walker.
    waterAt(x,z,y){
      return basins.some(({rect:[a,b,w,d],y:top})=>x>a&&x<a+w&&z>b&&z<b+d&&y>=top-.001&&y<=top+.025);
    },
    refresh,
    dispose(){for(const reset of restore.values())reset();restore.clear();}
  };
}
