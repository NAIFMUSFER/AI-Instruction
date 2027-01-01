/* The 2D plan's drawing of what stands on the land and of a roof's edge: pools, gardens, yards, parking, ramps,
   walls and gates, with their names and the legend's words. Drawn on #cwPlan by ui/connected-workspace.mjs, which
   draws the rooms; split out of it under the module size cap. Display only: it reads the plan and changes nothing. */
import {clearLabelSpot,paintOrder} from '../core/plan-labels.mjs';
import {siteFeatures,siteParking} from '../core/site-reading.mjs';
const $=id=>document.getElementById(id);
function svg(tag,attrs,parent,text){const e=document.createElementNS('http://www.w3.org/2000/svg',tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(text!==undefined)e.textContent=text;parent.append(e);return e;}
// The outline of a deck drawn in pieces, as [x1,z1,x2,z2] segments: every edge of every
// piece except the stretches where another piece lies against it (within 5 mm).
function deckOutline(rects,tol=.005){
  const out=[];
  for(const r of rects){
    const [x,z,w,d]=r;
    for(const [axis,fixed,a0,a1,low] of [['x',z,x,x+w,true],['x',z+d,x,x+w,false],['z',x,z,z+d,true],['z',x+w,z,z+d,false]]){
      const cover=[];
      for(const o of rects){
        if(o===r)continue;
        const [ox,oz,ow,od]=o,facing=axis==='x'?(low?oz+od:oz):(low?ox+ow:ox);
        if(Math.abs(facing-fixed)>tol)continue;
        const b0=axis==='x'?ox:oz,b1=axis==='x'?ox+ow:oz+od;
        if(Math.min(a1,b1)-Math.max(a0,b0)>tol)cover.push([Math.max(a0,b0),Math.min(a1,b1)]);
      }
      cover.sort((a,b)=>a[0]-b[0]);
      let at=a0;
      const edge=(u0,u1)=>out.push(axis==='x'?[u0,fixed,u1,fixed]:[fixed,u0,fixed,u1]);
      for(const [c0,c1] of cover){if(c0-at>tol)edge(at,c0);at=Math.max(at,c1);}
      if(a1-at>tol)edge(at,a1);
    }
  }
  return out;
}
// Owner 2026-11-29: «أضف مسبح» saved a pool in the site (site.garden) and the plan
// drew only rooms, so the edit looked lost. The ground floor now shows what the
// site holds outside the building: pools, gardens, decks, paving and gates.
// Designers write them as site.garden/paths/gates or as site.features.
const SITE_STYLE={pool:['#cfe6f5','#2b7bb9'],green:['#e2eed6','#8db27a'],deck:['#efe6d6','#b8a27e'],paving:['#ecebe6','#b5b2a8'],parking:['#d9d7cf','#8f8b80'],ramp:['#efe2c8','#8a6a3c'],steps:['#e9dfcf','#6e5a3e'],area:['none','#6f6a60']};
// What each colour of the ground-floor plan is, for the kinds drawn on it.
function siteLegend(kinds){
  const words={pool:'المسبح بالأزرق الفاتح.',green:'الحديقة بالأخضر.',deck:'سطح المسبح والتراس بالبيج.',
    parking:'المواقف بالرمادي الداكن، وكل موقف سيارة بإطار متقطع.',paving:'الممرات والأرضيات المرصوفة بالرمادي الفاتح.',
    access:'المنحدرات والدرجات بالبيج، والسهم إلى أعلاها.',area:'ما لا يعرف ACS شكله بخط متقطع حول حدوده مع اسمه.'};
  const drawn=kinds.includes('ramp')||kinds.includes('steps')?[...kinds,'access']:kinds;
  return ['pool','green','deck','parking','paving','access','area'].filter(k=>drawn.includes(k)).map(k=>words[k]).join(' ');
}
// The way up a ramp or steps climbs, from the site item it was read from (its rect is
// the same array siteFeatures passes on): an arrow to the high end, and for steps a
// line at each tread (launch test C-2: the clinic's ramp and steps were drawn as garden).
function accessMarks(f,site,g){
  const source=(Array.isArray(site?.features)?site.features:[]).find(s=>s&&s.rect===f.rect)||{};
  const dir=typeof source.direction==='string'?source.direction.toUpperCase():'';
  if(!['N','S','E','W'].includes(dir))return;
  const [x,z,w,d]=f.rect,alongZ=dir==='N'||dir==='S',length=alongZ?d:w,sign=dir==='S'||dir==='E'?1:-1;
  const stroke=SITE_STYLE[f.kind][1],cx=x+w/2,cz=z+d/2,end=length/2-Math.min(.15,length/6);
  const risers=Number.isInteger(source.risers)&&source.risers>1&&source.risers<=40?source.risers:0;
  if(f.kind==='steps')for(let k=1;k<risers;k++){const t=(alongZ?z:x)+length*k/risers;
    svg('line',{...(alongZ?{x1:x,y1:t,x2:x+w,y2:t}:{x1:t,y1:z,x2:t,y2:z+d}),stroke,'stroke-width':.04,'data-tread':k},g);}
  const [ax,ay,bx,by]=alongZ?[cx,cz-sign*end,cx,cz+sign*end]:[cx-sign*end,cz,cx+sign*end,cz];
  const head=Math.min(.45,length/3),ux=alongZ?0:sign,uy=alongZ?sign:0;
  const arrow=svg('path',{d:'M'+ax+' '+ay+'L'+bx+' '+by+'M'+(bx-head*(ux-uy*.6))+' '+(by-head*(uy+ux*.6))+'L'+bx+' '+by+'L'+(bx-head*(ux+uy*.6))+' '+(by-head*(uy-ux*.6)),
    fill:'none',stroke,'stroke-width':.06,'data-way-up':dir},g);
  return arrow;
}
function drawSiteFeatures(site,extent,rooms=[],layout=null,industrial){
  const plan=$('cwPlan'),kinds=[],order={paving:0,deck:1,green:2,pool:3,ramp:4,steps:4,area:5};
  const onPlot=r=>r[0]>=-.01&&r[1]>=-.01&&r[0]+r[2]<=site.w+.01&&r[1]+r[3]<=site.d+.01;
  const items=siteFeatures(site,industrial).filter(f=>f.kind==='gate'||onPlot(f.rect));
  // Parking is named on the plan, its stalls outlined, and its grey said in the legend (V-1).
  const parking=siteParking(site),key=(name,r)=>name+'|'+r.join(',');
  const parked=new Set(parking.filter(p=>p.rect).map(p=>key(p.name,p.rect)));
  // A ramp's, steps', yard's or car park's name (access) runs along a long narrow one and stays within it.
  // A name is written where nothing drawn after it covers it: a pool on a garden, the rooms
  // on a yard (launch QA round 2, V-102: «الحديقة الخلفية» was half behind the villa's pool).
  const label=(g,text,x,z,w,d,fill,access=false,covers=[])=>{let size=Math.min(extent*.022,Math.max(extent*.009,Math.min(w,d)*.28));
    const vertical=access&&d>w*1.5;
    if(access)size=Math.min(size,(vertical?d:w)*.9/Math.max(1,[...String(text||'')].length*.55));
    const at=clearLabelSpot(text,[x,z,w,d],covers,{size,min:Math.min(size,extent*.009),vertical});
    svg('text',{x:at.x,y:at.y,'text-anchor':'middle','font-size':at.size,fill,stroke:'#ffffff','stroke-width':at.size*.12,'paint-order':'stroke',
      ...(at.moved?{'data-label-moved':'true'}:{}),...(vertical?{transform:'rotate(-90 '+at.x+' '+at.y+')'}:{})},g,text);};
  // Painted by kind, and what lies within another after it (V-102: the villa's pool deck was
  // under its garden and its carport under the front yard, so neither was seen).
  const surfaces=items.filter(f=>f.rect&&f.kind!=='gate'),drawn=paintOrder(surfaces.map(f=>f.rect),surfaces.map(f=>order[f.kind])).map(i=>surfaces[i]);
  for(const [index,f] of drawn.entries()){
    const [x,z,w,d]=f.rect,car=f.kind==='paving'&&parked.has(key(f.name,f.rect)),[fill,stroke]=SITE_STYLE[car?'parking':f.kind]||SITE_STYLE.green;
    const g=svg('g',{class:'cw-site-feature','data-site-feature':car?'parking':f.kind},plan);
    const paint=f.clear_glass?'#8abac6':f.site_form?({leaf:'#a26029',canopy:'#eeeeee'}[f.site_form]||'#625951'):fill;
    svg('rect',{x,y:z,width:w,height:d,fill:paint,stroke,'stroke-width':.05,'stroke-dasharray':f.site_form||['paving','pool','ramp','steps'].includes(f.kind)?'none':'.25 .15'},g);
    const access=f.kind==='ramp'||f.kind==='steps';
    if(access)accessMarks(f,site,g);
    const name=f.kind==='pool'?(f.name||'مسبح')+' '+w+' × '+d+' م':car?(f.name||'مواقف السيارات'):f.name;
    // A paved yard is named too, its name kept within it (launch QA round 2, W-101: a warehouse's
    // «مواقف الشاحنات» and «ساحة الشاحنات والمناورة» were grey boxes with no name); a path is not.
    const yard=f.named||f.kind==='paving'&&!car&&Math.min(w,d)>=4&&w*d>=40;
    if(name&&w*d>=1.5&&(f.kind!=='paving'||car||yard))label(g,name,x,z,w,d,f.kind==='pool'?'#14507a':car||yard?'#3d3b35':access?'#4a3a22':'#35512a',access||yard||car,
      [...drawn.slice(index+1).map(later=>later.rect),...rooms]);
    const kind=car?'parking':f.kind;if(!kinds.includes(kind))kinds.push(kind);
  }
  for(const p of layout?.stalls?.length?[{stalls:layout.stalls,rect:parking.find(p=>p.rect)?.rect}]:parking){
    const stalls=p.stalls.filter(onPlot);if(!stalls.length)continue;
    const g=svg('g',{class:'cw-site-feature','data-site-feature':'parking-stalls'},plan);
    for(const [x,z,w,d] of stalls)svg('rect',{x,y:z,width:w,height:d,fill:'none',stroke:'#7d7a70','stroke-width':.05,'stroke-dasharray':'.3 .2'},g);
    if(p.rect&&onPlot(p.rect))continue;           // named on its surface above
    const x0=Math.min(...stalls.map(r=>r[0])),z0=Math.min(...stalls.map(r=>r[1])),x1=Math.max(...stalls.map(r=>r[0]+r[2])),z1=Math.max(...stalls.map(r=>r[1]+r[3]));
    label(g,p.name||'مواقف السيارات',x0,z0,x1-x0,z1-z0,'#3d3b35');
    if(!kinds.includes('parking'))kinds.push('parking');
  }
  for(const {rect:[x,y,width,height]} of layout?.walls||[])
    svg('rect',{x,y,width,height,fill:'#394855','data-site-feature':'boundary_wall'},plan);
  for(const f of layout?.gates??items.filter(f=>f.kind==='gate')){
    const half=(Number(f.width)||1)/2,at=Number(f.x);if(!Number.isFinite(at))continue;
    const line={N:[at-half,0,at+half,0],S:[at-half,site.d,at+half,site.d],W:[0,at-half,0,at+half],E:[site.w,at-half,site.w,at+half]}[f.edge];
    if(line)svg('line',{x1:line[0],y1:line[1],x2:line[2],y2:line[3],stroke:'#33463c','stroke-width':.3,'stroke-linecap':'round','data-site-feature':'gate'},plan);
  }
  return kinds;
}
export {deckOutline,drawSiteFeatures,siteLegend,svg};
