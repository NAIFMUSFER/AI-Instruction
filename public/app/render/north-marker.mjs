// Round 5 (2026-12-07): the 3D views from above («من أعلى», «من الأعلى», «مسقط علوي»)
// showed the plan with no north, while every sheet of the same design draws its arrow with
// «ش». A small marker, the sheets' arrow and letter, now sits in the corner of the 3D view
// whenever the camera looks down on the plan, and turns with the camera: the arrow points
// where the plan's north is on the screen, the letter stays upright beyond its tip.
//
// North is the sheets' own (acs_geometry_contract.plan_north_deg): the top of the plan,
// which is the model's -z, turned clockwise by the north the owner stated for the drawing
// his plan was read from. As on the sheets it is plan north, never a claimed true north.
// Shared by the signed-in viewers (ui/approved-viewer.mjs) and the visitor's
// (ui/workspace-ui-wiring.js), as render/frame-bounds.mjs is: declared by the 3D viewer
// route (tools/frontend_viewer.txt), imported statically by the visitor's.

// The owner's «where is north on my drawing» (acs_plan_sources.NORTH), degrees clockwise
// from the top of the page (acs_geometry_contract.PLAN_NORTH_DEG).
export const PLAN_NORTH_DEG={up:0,right:90,down:180,left:270};

// The plan's north from a building's meta, as the sheets draw it: the stated north of the
// drawing it was read from («arrow»: the north read from its own arrow), else the top (0).
export function planNorthDeg(meta){
  const source=meta&&typeof meta==='object'?meta.acs_plan_source:null;
  let north=source&&typeof source==='object'?source.north:null;
  if(north==='arrow')north=meta.north_read;
  return typeof north==='string'&&Object.hasOwn(PLAN_NORTH_DEG,north)?PLAN_NORTH_DEG[north]:0;
}

// Where the plan's north points on the screen, in degrees clockwise from the screen's up,
// for a camera looking down steeply enough (`steep`, the sine of its angle below the
// horizon: 0.7 is some 44 degrees; the designer's «من أعلى» camera looks 52 degrees down,
// acs_designer_draw._cameras); null when it looks across rather than down. The camera's own
// axes (its world matrix: right, up, back) say it, so an orbit turns the arrow with it.
export function northOnScreen(camera,northDeg=0,steep=.7){
  camera.updateMatrixWorld?.();
  const e=camera.matrixWorld.elements;
  const back=Math.hypot(e[8],e[9],e[10])||1;
  if(e[9]/back<steep)return null;                   // the camera looks along -back: down when back.y is near 1
  const t=northDeg*Math.PI/180,nx=Math.sin(t),nz=-Math.cos(t);
  const right=nx*e[0]+nz*e[2],up=nx*e[4]+nz*e[6];
  if(Math.hypot(right,up)<1e-6)return null;
  const deg=Math.atan2(right,up)*180/Math.PI;
  return Math.round(deg*10)/10;
}

const SVG='http://www.w3.org/2000/svg';
const INK='#1c2a24';
function svg(doc,name,attrs,parent){const node=doc.createElementNS(SVG,name);for(const [k,v]of Object.entries(attrs))node.setAttribute(k,String(v));parent?.append(node);return node;}

// The marker in `host` (a positioned element over the canvas): a white disc with the
// sheets' arrow (one half filled) and «ش» beyond its tip, 64 px, in the top left corner
// (the inline end on these right-to-left pages, where no card or badge sits: the
// .acs-north-marker rule in styles/connected-workspace.css), or where place() puts it
// ({top, left} in px: the visitor's, under its banner). It is made the first time the camera looks down, so
// the page as served carries none of it (no style= at boot: test_accessibility.js).
// update(camera) shows and turns it, or hides it when the camera does not look down (a
// north given to update replaces the one it was made with); state() says what it shows.
export function createNorthMarker(host,{northDeg=0,place=null}={}){
  let box=null,arrow=null,letter=null,shown=null,at='';
  const make=()=>{
    const doc=host.ownerDocument;
    box=doc.createElement('div');box.className='acs-north-marker';box.hidden=true;
    box.setAttribute('role','img');box.setAttribute('aria-label','الشمال (ش): شمال المخطط كما في اللوحات');
    const art=svg(doc,'svg',{viewBox:'-32 -32 64 64',width:64,height:64,'aria-hidden':'true',focusable:'false'},box);
    svg(doc,'circle',{r:17,fill:'#ffffff','fill-opacity':.9,stroke:INK,'stroke-width':1.3},art);
    arrow=svg(doc,'g',{},art);
    svg(doc,'polygon',{points:'0,-14.5 -6,9 0,4.5',fill:INK,stroke:INK,'stroke-width':1,'stroke-linejoin':'round'},arrow);
    svg(doc,'polygon',{points:'0,-14.5 6,9 0,4.5',fill:'#ffffff',stroke:INK,'stroke-width':1.3,'stroke-linejoin':'round'},arrow);
    letter=svg(doc,'text',{x:0,y:-24,'text-anchor':'middle','dominant-baseline':'central','font-size':14,'font-weight':700,
      'font-family':'system-ui,"Segoe UI",Tahoma,"Noto Sans Arabic",sans-serif',fill:INK,stroke:'#ffffff','stroke-width':3.5,'paint-order':'stroke','stroke-linejoin':'round'},art);
    letter.textContent='ش';
    host.append(box);
  };
  return {
    get element(){return box;},
    update(camera,north=northDeg){
      if(Number.isFinite(north))northDeg=north;
      const angle=northOnScreen(camera,northDeg);
      if(angle===null&&!box)return;
      if(!box)make();
      if(angle!==null&&place){
        const spot=place(),key=Math.round(spot.top)+','+Math.round(spot.left);
        if(key!==at){at=key;box.style.top=Math.round(spot.top)+'px';box.style.left=Math.round(spot.left)+'px';}
      }
      if(angle===shown)return;
      shown=angle;box.hidden=angle===null;
      if(angle===null)return;
      const t=angle*Math.PI/180;
      arrow.setAttribute('transform','rotate('+angle+')');
      letter.setAttribute('x',String(Math.round(Math.sin(t)*24*10)/10));letter.setAttribute('y',String(Math.round(-Math.cos(t)*24*10)/10));
      box.dataset.angle=String(angle);
    },
    state:()=>({shown:shown!==null,angle:shown,northDeg}),
    dispose(){box?.remove();box=null;shown=null;},
  };
}
