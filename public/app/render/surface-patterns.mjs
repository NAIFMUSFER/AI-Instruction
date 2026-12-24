// Patterned surfaces for the furniture and joinery of the 3D view (render/staging.mjs).
//
// PRESENTATION ONLY. Each pattern is drawn by the page itself on a small canvas: no file is
// fetched and no one's picture is used. A pattern tiles, and is laid out in metres. Two kinds:
//   tone      near white with its own bump; the piece's colour multiplies it (cloth, wood, stone,
//             cardboard), so one image serves every colour of a surface
//   coloured  drawn in the interior scheme's own colours (carpets, woven bands)
// Where there is no canvas (Node, a very old browser) every pattern is null and the surface keeps
// its plain colour.
import * as THREE from 'three';

function seeded(seed){let a=seed>>>0;return()=>{a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}
function sheet(w,h){
  if(typeof document==='undefined'||typeof document.createElement!=='function')return null;
  const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
  const g=canvas.getContext?.('2d');return g?{canvas,g,w,h}:null;
}
const grey=v=>{const k=Math.round(Math.min(1,Math.max(0,v))*255);return`rgb(${k},${k},${k})`;};
// One image as colour and as height: `draw(g,w,h,tone)` is called twice, tone(v) giving the ink.
function pair(w,h,draw){
  const colour=sheet(w,h),bump=sheet(w,h);if(!colour||!bump)return null;
  draw(colour.g,w,h,false);draw(bump.g,w,h,true);return{colour:colour.canvas,bump:bump.canvas};
}
// Wraps a drawing round the sheet's edges, so the pattern tiles.
function around(w,h,x,y,r,put){for(const dx of[-w,0,w])for(const dy of[-h,0,h])if(x+dx+r>0&&x+dx-r<w&&y+dy+r>0&&y+dy-r<h)put(x+dx,y+dy);}

const DRAW={
  // linen: crossed threads of uneven weight, with a slub here and there
  cloth:()=>pair(256,256,(g,w,h,bump)=>{
    const R=seeded(11);g.fillStyle=grey(bump?.5:.93);g.fillRect(0,0,w,h);
    for(let k=0;k<128;k++){const v=bump?.36+R()*.5:.84+R()*.16;g.globalAlpha=.5;g.fillStyle=grey(v);g.fillRect(k*2,0,1.2,h);}
    for(let k=0;k<128;k++){const v=bump?.36+R()*.5:.84+R()*.16;g.globalAlpha=.5;g.fillStyle=grey(v);g.fillRect(0,k*2,w,1.2);}
    for(let k=0;k<90;k++){const across=R()<.5,x=R()*w,y=R()*h,l=8+R()*26;g.globalAlpha=.4;g.fillStyle=grey(bump?.95:R()<.5?.78:1);
      around(w,h,x,y,l,(a,b)=>g.fillRect(a,b,across?l:1.4,across?1.4:l));}
    g.globalAlpha=1;
  }),
  // timber: long grain along x, a few cathedral figures and pores
  wood:()=>pair(512,256,(g,w,h,bump)=>{
    const R=seeded(23);g.fillStyle=grey(bump?.6:.9);g.fillRect(0,0,w,h);
    for(let k=0;k<150;k++){
      const y=R()*h,a=1.5+R()*4,p=R()*6.28,t=.5+R()*2.2,dark=R();g.globalAlpha=.10+R()*.3;g.strokeStyle=grey(bump?.2+dark*.5:.5+dark*.5);g.lineWidth=t;
      for(const dy of[-h,0,h]){g.beginPath();for(let x=0;x<=w;x+=16){const v=y+dy+Math.sin(x/w*6.2832+p)*a+Math.sin(x/w*12.566+p*2)*a*.35;x?g.lineTo(x,v):g.moveTo(x,v);}g.stroke();}
    }
    for(let k=0;k<420;k++){g.globalAlpha=.3;g.fillStyle=grey(bump?.1:.45);const x=R()*w,y=R()*h,l=4+R()*16;around(w,h,x,y,l,(a,b)=>g.fillRect(a,b,l,.8));}
    g.globalAlpha=1;
  }),
  // polished stone: faint clouding under a few soft veins
  stone:()=>pair(512,512,(g,w,h,bump)=>{
    const R=seeded(37);g.fillStyle=grey(bump?.5:.97);g.fillRect(0,0,w,h);if(bump)return;
    for(let k=0;k<46;k++){const x=R()*w,y=R()*h,r=50+R()*110,v=R()<.6?.86:1;around(w,h,x,y,r,(a,b)=>{const f=g.createRadialGradient(a,b,0,a,b,r);f.addColorStop(0,`rgba(${v*255|0},${v*252|0},${v*246|0},.28)`);f.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=f;g.fillRect(a-r,b-r,2*r,2*r);});}
    g.lineCap='round';
    for(let k=0;k<11;k++){
      let x=R()*w,y=R()*h,a=R()*6.28;const pts=[[x,y]];for(let s=0;s<34;s++){a+=(R()-.5)*.55;x+=Math.cos(a)*13;y+=Math.sin(a)*13;pts.push([x,y]);}
      // a soft wide band under a pale thread: a thin dark line on a pale floor reads as a crack
      g.strokeStyle=k%3?'rgb(196,188,176)':'rgb(172,161,146)';
      for(const [wide,alpha] of[[15,.05],[8,.07],[3.5,.1],[k%3?.8:1.3,.2]]){
        g.lineWidth=wide;g.globalAlpha=alpha;
        for(const dx of[-w,0,w])for(const dy of[-h,0,h]){g.beginPath();pts.forEach(([p,q],i)=>i?g.lineTo(p+dx,q+dy):g.moveTo(p+dx,q+dy));g.stroke();}
      }
    }
    g.globalAlpha=1;
  }),
  // stone cladding, 1.2 m each way: four courses of sawn blocks, each its own shade, open joints
  ashlar:()=>pair(512,512,(g,w,h,bump)=>{
    const R=seeded(53),course=h/4;g.fillStyle=grey(bump?.05:.52);g.fillRect(0,0,w,h);
    for(let r=0;r<4;r++){
      const from=w*(.1+R()*.2+.17*(r%2)),joints=[from,from+w*(.3+R()*.1),from+w*(.64+R()*.08),from+w];
      for(let n=0;n<3;n++){
        const x=joints[n]+1.5,l=joints[n+1]-joints[n]-3,y=r*course+1.5,v=.88+R()*.12,veins=Array.from({length:9},()=>[R(),R(),R()]);
        for(const dx of[-w,0]){g.globalAlpha=1;g.fillStyle=grey(bump?.66:v);g.fillRect(x+dx,y,l,course-3);g.globalAlpha=.16;
          for(const[t,wide,dark]of veins){g.fillStyle=grey(bump?.4:dark<.6?v*.84:1);g.fillRect(x+dx+1,y+3+t*(course-10),l-2,1+wide*2.4);}}
      }
    }
    g.globalAlpha=1;
  }),
  // roof pavers, 1.2 m each way: nine tiles of 40 cm, each a little lighter or darker, sunk joints
  pavers:()=>pair(512,512,(g,w,h,bump)=>{
    const R=seeded(67),step=w/3;g.fillStyle=grey(bump?.1:.62);g.fillRect(0,0,w,h);
    for(let r=0;r<3;r++)for(let k=0;k<3;k++){
      const v=.86+R()*.13,x=k*step+3,y=r*step+3,l=step-6;g.globalAlpha=1;g.fillStyle=grey(bump?.7:v);g.fillRect(x,y,l,l);
      for(let n=0;n<150;n++){g.globalAlpha=.25*R();g.fillStyle=grey(R()<.5?v*.8:1);g.fillRect(x+R()*(l-3),y+R()*(l-3),1+R()*2,1+R()*2);}
    }
    g.globalAlpha=1;
  }),
  // upright battens, eight to the metre, dark between: along x, a metre each way
  slats:()=>pair(512,256,(g,w,h,bump)=>{
    const R=seeded(71),step=w/8;g.fillStyle=grey(bump?0:.2);g.fillRect(0,0,w,h);
    for(let k=0;k<8;k++){const v=.8+R()*.2;g.fillStyle=grey(bump?.9:v);g.fillRect(k*step+6,0,step-15,h);g.fillStyle=grey(bump?.5:v*.72);g.fillRect(k*step+step-15,0,5,h);
      for(let n=0;n<9;n++){g.globalAlpha=.22;g.fillStyle=grey(bump?.7:v*.72);g.fillRect(k*step+8+R()*(step-22),0,1+R()*1.6,h);}g.globalAlpha=1;}
  }),
  // one face of a cardboard box: taped seam, soft worn edges, a label and the handling marks
  carton:()=>pair(256,256,(g,w,h,bump)=>{
    const R=seeded(41);g.fillStyle=grey(bump?.55:.95);g.fillRect(0,0,w,h);
    for(let y=0;y<h;y+=4){g.globalAlpha=.12;g.fillStyle=grey(bump?(y%8?.7:.4):(y%8?1:.86));g.fillRect(0,y,w,2);}
    g.globalAlpha=1;g.strokeStyle=grey(bump?.2:.62);g.lineWidth=5;g.strokeRect(0,0,w,h);
    g.fillStyle=bump?grey(.7):'rgb(226,205,170)';g.fillRect(0,h*.45,w,h*.1);g.fillStyle=grey(bump?.3:.72);g.fillRect(0,h*.497,w,1.6);
    if(!bump){
      g.fillStyle='rgb(252,251,247)';g.fillRect(w*.58,h*.62,w*.3,h*.22);g.fillStyle='rgb(70,66,60)';
      for(let k=0;k<17;k++){const t=R()<.5?1.4:3;g.fillRect(w*.61+k*4,h*.72,t,h*.085);}g.fillRect(w*.61,h*.65,w*.16,3);g.fillRect(w*.61,h*.68,w*.11,2.4);
      g.strokeStyle='rgb(92,72,50)';g.lineWidth=3.2;for(const x of[.13,.25]){g.beginPath();g.moveTo(w*x,h*.84);g.lineTo(w*x,h*.68);g.moveTo(w*(x-.035),h*.73);g.lineTo(w*x,h*.675);g.lineTo(w*(x+.035),h*.73);g.stroke();}
      g.beginPath();g.moveTo(w*.08,h*.865);g.lineTo(w*.3,h*.865);g.stroke();
    }
  }),
};

// -------------------------------------------------------------- coloured ----
// `ink` is a scheme's five woven colours: ground, line, deep, warm, light (CSS colours).
function star(g,cx,cy,r,n=8,inner=.54){g.beginPath();for(let k=0;k<2*n;k++){const a=k*Math.PI/n-Math.PI/2,q=k%2?r*inner:r;k?g.lineTo(cx+Math.cos(a)*q,cy+Math.sin(a)*q):g.moveTo(cx+Math.cos(a)*q,cy+Math.sin(a)*q);}g.closePath();}
function lozenge(g,cx,cy,rx,ry){g.beginPath();g.moveTo(cx,cy-ry);g.lineTo(cx+rx,cy);g.lineTo(cx,cy+ry);g.lineTo(cx-rx,cy);g.closePath();}
// wool: a knotted, slightly uneven surface over whatever was drawn
function wool(g,w,h,seed,strength=.1){
  const R=seeded(seed);for(let y=0;y<h;y+=2){g.globalAlpha=strength*(.35+R()*.65);g.fillStyle=R()<.5?'#000':'#fff';g.fillRect(0,y,w,1);}
  for(let k=0;k<w*h/90;k++){g.globalAlpha=strength*R();g.fillStyle=R()<.5?'#000':'#fff';g.fillRect(R()*w,R()*h,2,2);}
  g.globalAlpha=1;
}
const WOVEN={
  // the field of a carpet: eight-pointed stars in a lattice with small lozenges between
  field:(g,w,h,ink)=>{
    g.fillStyle=ink.ground;g.fillRect(0,0,w,h);
    const cell=(cx,cy)=>{
      g.strokeStyle=ink.line;g.lineWidth=w*.012;star(g,cx,cy,w*.215);g.fillStyle=ink.deep;g.fill();g.stroke();
      star(g,cx,cy,w*.145);g.fillStyle=ink.warm;g.fill();star(g,cx,cy,w*.085);g.fillStyle=ink.light;g.fill();star(g,cx,cy,w*.04,4,.5);g.fillStyle=ink.deep;g.fill();
    };
    for(const[x,y]of[[0,0],[1,0],[0,1],[1,1],[.5,.5]])cell(x*w,y*h);
    g.strokeStyle=ink.line;g.lineWidth=w*.01;
    for(const[x,y]of[[.5,0],[0,.5],[.5,1],[1,.5]]){lozenge(g,x*w,y*h,w*.13,h*.13);g.stroke();lozenge(g,x*w,y*h,w*.085,h*.085);g.fillStyle=ink.warm;g.fill();lozenge(g,x*w,y*h,w*.035,h*.035);g.fillStyle=ink.light;g.fill();}
  },
  // a quieter field for sitting rooms: one tone on another, a broken trellis
  calm:(g,w,h,ink)=>{
    g.fillStyle=ink.calm;g.fillRect(0,0,w,h);g.globalAlpha=.5;g.strokeStyle=ink.calmLine;g.lineWidth=w*.014;
    for(const[x,y]of[[.5,.5],[0,0],[1,0],[0,1],[1,1]]){lozenge(g,x*w,y*h,w*.36,h*.36);g.stroke();g.globalAlpha=.34;lozenge(g,x*w,y*h,w*.27,h*.27);g.stroke();star(g,x*w,y*h,w*.1);g.fillStyle=ink.calmLine;g.fill();g.globalAlpha=.5;}
    g.globalAlpha=1;
  },
  // the running border: a row of points facing each other across a guarded band
  border:(g,w,h,ink)=>{
    g.fillStyle=ink.deep;g.fillRect(0,0,w,h);g.fillStyle=ink.light;g.fillRect(0,h*.09,w,h*.045);g.fillRect(0,h*.865,w,h*.045);g.fillStyle=ink.warm;g.fillRect(0,h*.155,w,h*.025);g.fillRect(0,h*.82,w,h*.025);
    for(let k=0;k<2;k++){const x=w*(k+.5)/2;lozenge(g,x,h*.5,w*.19,h*.25);g.fillStyle=ink.warm;g.fill();lozenge(g,x,h*.5,w*.115,h*.15);g.fillStyle=ink.light;g.fill();lozenge(g,x,h*.5,w*.05,h*.065);g.fillStyle=ink.deep;g.fill();}
    g.fillStyle=ink.light;for(let k=0;k<=2;k++){const x=w*k/2;for(const s of[-1,1]){g.beginPath();g.moveTo(x-w*.075,h*(.5+s*.3));g.lineTo(x+w*.075,h*(.5+s*.3));g.lineTo(x,h*(.5+s*.1));g.closePath();g.fill();}}
  },
  // the same border for a quiet carpet, in its two tones
  quiet:(g,w,h,ink)=>WOVEN.border(g,w,h,{deep:ink.calmLine,light:ink.calm,warm:ink.calm}),
  // Sadu: the striped and stepped weaving of a majlis, lying along x
  sadu:(g,w,h,ink)=>{
    const bands=[[0,.06,ink.deep],[.06,.03,ink.light],[.09,.05,ink.warm],[.14,.02,ink.light],[.16,.24,ink.ground],[.40,.02,ink.light],[.42,.16,ink.deep],[.58,.02,ink.light],[.60,.24,ink.ground],[.84,.02,ink.light],[.86,.05,ink.warm],[.91,.03,ink.light],[.94,.06,ink.deep]];
    for(const[y,t,c]of bands){g.fillStyle=c;g.fillRect(0,y*h,w,t*h+1);}
    const n=6,s=w/n;
    for(let k=0;k<n;k++){const x=(k+.5)*s;
      for(const[y,up]of[[.16,1],[.60,1]]){g.fillStyle=ink.light;g.beginPath();g.moveTo(x-s*.5,(y+.24)*h);g.lineTo(x,(y+.04)*h);g.lineTo(x+s*.5,(y+.24)*h);g.closePath();g.fill();g.fillStyle=ink.warm;g.beginPath();g.moveTo(x-s*.3,(y+.24)*h);g.lineTo(x,(y+.12)*h);g.lineTo(x+s*.3,(y+.24)*h);g.closePath();g.fill();}
      lozenge(g,x,h*.5,s*.36,h*.07);g.fillStyle=ink.light;g.fill();lozenge(g,x,h*.5,s*.2,h*.04);g.fillStyle=ink.warm;g.fill();}
  },
};

const cache=new Map();
function texture(canvas,colour){
  const t=new THREE.CanvasTexture(canvas);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.anisotropy=8;t.colorSpace=colour?THREE.SRGBColorSpace:THREE.NoColorSpace;
  t.userData.acsPattern=true;return t;
}
/** {map,bumpMap} of a tone pattern, one per page and never disposed by a staging; null without a canvas. */
export function tonePattern(name){
  if(!cache.has(name)){const made=DRAW[name]?.();cache.set(name,made?{map:texture(made.colour,true),bumpMap:texture(made.bump,false)}:null);}
  return cache.get(name);
}
/** The map of a woven pattern in a scheme's colours, kept by the scheme's name. */
export function wovenPattern(name,scheme,ink){
  const key=`${name}|${scheme}`;
  if(!cache.has(key)){
    const size=name==='sadu'?[512,256]:name==='border'||name==='quiet'?[256,128]:[512,512],s=sheet(...size);
    if(s){WOVEN[name](s.g,s.w,s.h,ink);wool(s.g,s.w,s.h,size[0]+name.length*7);}
    cache.set(key,s?texture(s.canvas,true):null);
  }
  return cache.get(key);
}

// ---------------------------------------------------------------- sheets ----
// Painted steel and packing of a warehouse (render/warehouse-kit.mjs), in their own colours.
const SHEET={
  // a rack post: blue paint, the pairs of keyholes its beams hook into; half a metre high
  upright:[64,256,(g,w,h)=>{g.fillStyle='#2a57a0';g.fillRect(0,0,w,h);g.fillStyle='#234a8a';g.fillRect(0,0,w*.12,h);g.fillRect(w*.88,0,w*.12,h);
    g.fillStyle='#0e1a30';for(let y=0;y<5;y++)for(const x of[.3,.7]){g.beginPath();g.ellipse(w*x,h*(y+.5)/5,w*.075,h*.034,0,0,6.3);g.fill();}}],
  // a load beam, a metre long: orange, a white location label with its bar code
  beam:[512,128,(g,w,h)=>{g.fillStyle='#e8731e';g.fillRect(0,0,w,h);g.fillStyle='rgba(120,48,6,.35)';g.fillRect(0,0,w,h*.012);
    g.fillStyle='#fbfaf5';g.fillRect(w*.4,h*.02,w*.2,h*.08);g.fillStyle='#26221c';for(let k=0;k<20;k++)g.fillRect(w*.415+k*3.6,h*.035,k%3?1.4:2.4,h*.05);}],
  // the front edge of a picking shelf: a label holder with small tickets
  edge:[512,64,(g,w,h)=>{g.fillStyle='#d9dcdf';g.fillRect(0,0,w,h);for(let k=0;k<4;k++){g.fillStyle=k%4===2?'#f3d34a':'#fdfdfb';g.fillRect(w*(k+.2)/4,0,w*.13,h*.7);g.fillStyle='#3a3a38';g.fillRect(w*(k+.24)/4,h*.1,w*.07,h*.12);}}],
  // welded wire, cut out: half a metre holds ten wires one way and five the other
  wire:[256,256,(g,w,h)=>{g.clearRect(0,0,w,h);g.fillStyle='#fff';for(let k=0;k<10;k++)g.fillRect(k*w/10,0,5,h);for(let k=0;k<5;k++)g.fillRect(0,k*h/5,w,7);}],
  // cartons under stretch film: their courses seen through it, the film's bright folds over them
  film:[256,256,(g,w,h)=>{const R=seeded(61);g.fillStyle='#cdbb9f';g.fillRect(0,0,w,h);g.strokeStyle='rgba(90,66,40,.5)';g.lineWidth=2.5;
    for(let y=0;y<=4;y++){g.beginPath();g.moveTo(0,y*h/4);g.lineTo(w,y*h/4);g.stroke();for(let x=0;x<=3;x++){g.beginPath();g.moveTo((x+(y%2)*.5)*w/3,y*h/4);g.lineTo((x+(y%2)*.5)*w/3,(y+1)*h/4);g.stroke();}}
    g.fillStyle='rgba(240,246,250,.42)';g.fillRect(0,0,w,h);for(let k=0;k<46;k++){const y=R()*h,a=(R()-.5)*50;g.strokeStyle=`rgba(255,255,255,${.12+R()*.4})`;g.lineWidth=1+R()*5;g.beginPath();g.moveTo(0,y);g.lineTo(w,y+a);g.stroke();}}],
  hazard:[128,128,(g,w,h)=>{g.fillStyle='#f0b51c';g.fillRect(0,0,w,h);g.fillStyle='#1d1d1b';for(let k=-1;k<3;k++){g.beginPath();g.moveTo(k*w/1-0,h);g.lineTo(k*w+w*.5,h);g.lineTo(k*w+w*1.5,0);g.lineTo(k*w+w,0);g.closePath();g.fill();}}],
  // the inside of a sectional loading door: five insulated panels, one with its row of lights
  sectional:[256,320,(g,w,h)=>{g.fillStyle='#dfe3e5';g.fillRect(0,0,w,h);for(let k=0;k<5;k++){const y=k*h/5;const f=g.createLinearGradient(0,y,0,y+h/5);f.addColorStop(0,'#f1f3f4');f.addColorStop(.9,'#d3d8db');f.addColorStop(1,'#8d969b');g.fillStyle=f;g.fillRect(0,y,w,h/5);g.fillStyle='rgba(120,130,136,.4)';for(let n=1;n<4;n++)g.fillRect(0,y+n*h/20,w,1);}
    for(const x of[.2,.5,.8]){g.fillStyle='#6f7a80';g.fillRect(w*(x-.1),h*.445,w*.2,h*.11);g.fillStyle='#cfe3ee';g.fillRect(w*(x-.085),h*.458,w*.17,h*.084);}}],
  // ribbed roof sheeting, a metre wide
  ribs:[256,32,(g,w,h)=>{g.fillStyle='#f2f3f3';g.fillRect(0,0,w,h);for(let k=0;k<5;k++){const x=k*w/5,f=g.createLinearGradient(x,0,x+w/5,0);f.addColorStop(0,'#aeb3b6');f.addColorStop(.12,'#ffffff');f.addColorStop(.3,'#e4e6e7');f.addColorStop(.86,'#dfe2e3');f.addColorStop(1,'#a9aeb1');g.fillStyle=f;g.fillRect(x,0,w/5+1,h);}}],
};
/** Numbers 1 to 32 in white on nothing, eight across and four down: for the doors of a yard. */
export function numberSheet(){
  const key='sheet|numbers';
  if(!cache.has(key)){const s=sheet(1024,512);if(s){const g=s.g;g.clearRect(0,0,1024,512);g.fillStyle='#fff';g.font='700 92px sans-serif';g.textAlign='center';g.textBaseline='middle';for(let k=0;k<32;k++)g.fillText(String(k+1),128*(k%8)+64,128*Math.floor(k/8)+68);}
    cache.set(key,s?texture(s.canvas,true):null);}
  return cache.get(key);
}
/** One painted sheet, kept for the page; null without a canvas. */
export function sheetPattern(name){
  const key='sheet|'+name;
  if(!cache.has(key)){const[w,h,draw]=SHEET[name],s=sheet(w,h);if(s)draw(s.g,w,h);cache.set(key,s?texture(s.canvas,true):null);}
  return cache.get(key);
}
