// Round 5 (2026-12-07): the 3D views from above («من أعلى» on the designer's model, «من الأعلى»
// on the approved one, «مسقط علوي» on the visitor's) showed the plan with no north, while every
// sheet draws its arrow with «ش». render/north-marker.mjs: where the plan's north points on the
// screen for a camera looking down, turned with it; nothing when it looks across; the sheets'
// own north (the plan's top, -z, turned as the owner stated). Run from the repository root, so
// that `three` resolves. The marker in real Chromium, at 393 px, is checked in
// test_r4_viewers_browser.cjs (the signed-in viewers) and test_guest_tour_browser.cjs (the visitor).
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as THREE from 'three';
import {PLAN_NORTH_DEG,planNorthDeg,northOnScreen,createNorthMarker} from '../../public/app/render/north-marker.mjs';

const source=path=>readFileSync(new URL('../../public/'+path,import.meta.url),'utf8');
let passed=0;const pass=label=>{passed++;console.log('PASS '+label);};
const looking=(from,to=[0,0,0])=>{const c=new THREE.PerspectiveCamera(45,1,.1,1000);c.position.set(...from);c.lookAt(...to);c.updateMatrixWorld();return c;};
const near=(got,want,what)=>assert.ok(got!==null&&Math.abs(((got-want+540)%360)-180)<=1,what+': '+got+' (want '+want+')');

// ---- the sheets' north, from the building's meta (acs_geometry_contract.plan_north_deg)
{
  assert.deepEqual(PLAN_NORTH_DEG,{up:0,right:90,down:180,left:270});
  assert.equal(planNorthDeg(undefined),0,'no meta: the top of the plan');
  assert.equal(planNorthDeg({}),0);
  assert.equal(planNorthDeg({acs_plan_source:{north:'right'}}),90,'the owner said north is on the right of his drawing');
  assert.equal(planNorthDeg({acs_plan_source:{north:'arrow'},north_read:'down'}),180,'read from the drawing\'s own arrow');
  assert.equal(planNorthDeg({acs_plan_source:{north:'arrow'},north_read:'unknown'}),0,'an arrow that could not be read: the top, as the sheets draw it');
  assert.equal(planNorthDeg({acs_plan_source:{north:'unknown'}}),0);
  // The same table as the sheets'.
  const contract=readFileSync(new URL('../../acs_geometry_contract.py',import.meta.url),'utf8');
  assert.match(contract,/PLAN_NORTH_DEG = \{'up': 0, 'right': 90, 'down': 180, 'left': 270\}/);
  pass('the marker\'s north is the sheets\' north: the top of the plan, turned as the owner stated');
}

// ---- where north is on the screen
{
  // Straight down from a little south of the plan (the visitor's «مسقط علوي», the designer's
  // «من أعلى»): the screen's top is the plan's top, -z, so the arrow points up.
  near(northOnScreen(looking([0,30,.02])),0,'from above, south of centre');
  // From a little north (the approved «من الأعلى» when the street is on the north): north is down.
  near(northOnScreen(looking([0,30,-.6])),180,'from above, north of centre');
  // Turned a quarter: from above, a little east of centre, the screen's top is the west, so
  // north is on the right (a map turned a quarter clockwise); from the west, on the left.
  near(northOnScreen(looking([.6,30,0])),90,'from above, east of centre: north to the right');
  near(northOnScreen(looking([-.6,30,0])),-90,'from above, west of centre: north to the left');
  // A floor seen from above (the designer's floor buttons: direction (.3, 1, .6)).
  const floor=looking([3,10,6]);assert.notEqual(northOnScreen(floor),null,'a floor from above shows it');
  // The designer's «من أعلى» camera, 52 degrees down (acs_designer_draw._cameras: _orbit(d, 25, 52)).
  const e=52*Math.PI/180;assert.notEqual(northOnScreen(looking([Math.cos(e)*30,Math.sin(e)*30,0])),null,'the designer\'s «من أعلى», 52° down, shows it');
  assert.equal(northOnScreen(looking([Math.cos(40*Math.PI/180)*30,Math.sin(40*Math.PI/180)*30,0])),null,'40° down is still a view across');
  // A plan north the owner stated: «right» turns the arrow a quarter clockwise.
  near(northOnScreen(looking([0,30,.02]),90),90,'north on the right of the plan');
  near(northOnScreen(looking([0,30,.02]),180),180,'north at the bottom of the plan');
  // Looking across (the facade, the street, a walk): no plan, no arrow.
  assert.equal(northOnScreen(looking([20,8,20])),null,'a facade view');
  assert.equal(northOnScreen(looking([0,1.6,10],[0,1.6,0])),null,'eye level');
  // An orbit over the plan turns the arrow with the camera.
  const a=northOnScreen(looking([0,30,.6])),b=northOnScreen(looking([.42,30,.42]));
  near(b-a,45,'an eighth of a turn round the plan');
  pass('the arrow points where the plan\'s north is on the screen, turns with an orbit, and is not shown looking across');
}

// ---- the marker itself: made the first time the camera looks down, then shown and turned
{
  const made=[];
  const node=tag=>{const n={tag,attrs:{},children:[],dataset:{},style:{},hidden:false,textContent:'',
    setAttribute(k,v){this.attrs[k]=String(v);},append(c){this.children.push(c);},remove(){this.removed=true;},className:''};return n;};
  const doc={createElement:tag=>{const n=node(tag);made.push(n);return n;},createElementNS:(ns,tag)=>{const n=node(tag);made.push(n);return n;}};
  const host={ownerDocument:doc,children:[],append(c){this.children.push(c);}};
  const marker=createNorthMarker(host,{northDeg:0});
  marker.update(looking([20,8,20]));
  assert.equal(made.length,0,'nothing is made while the camera looks across: the page as served carries none of it');
  assert.deepEqual(marker.state(),{shown:false,angle:null,northDeg:0});
  marker.update(looking([0,30,.02]));
  const box=host.children[0];
  assert.equal(box.className,'acs-north-marker');assert.equal(box.hidden,false);
  assert.equal(box.attrs.role,'img');assert.match(box.attrs['aria-label'],/^الشمال \(ش\)/);
  const letter=made.find(n=>n.tag==='text');assert.equal(letter.textContent,'ش','the sheets\' letter');
  assert.deepEqual({x:letter.attrs.x,y:letter.attrs.y},{x:'0',y:'-24'},'«ش» beyond the tip, upright');
  assert.deepEqual(Object.keys(box.style),[],'no inline style: the look is in styles/connected-workspace.css');
  marker.update(looking([.6,30,0]));
  const arrow=made.find(n=>n.tag==='g');
  assert.equal(arrow.attrs.transform,'rotate(90)');assert.deepEqual({x:letter.attrs.x,y:letter.attrs.y},{x:'24',y:'0'});
  assert.equal(marker.state().shown,true);
  marker.update(looking([20,8,20]));
  assert.equal(box.hidden,true,'hidden again looking across');
  // The visitor's place(): under its banner.
  const placed=createNorthMarker(host,{place:()=>({top:96.4,left:10})});placed.update(looking([0,30,.02]));
  assert.deepEqual(host.children[1].style,{top:'96px',left:'10px'});
  pass('the marker is made on the first look down, «ش» upright beyond the turned arrow, hidden looking across');
}

// ---- where it is drawn: the three viewers and the stylesheet
{
  const viewer=source('app/ui/approved-viewer.mjs'),visitor=source('app/ui/workspace-ui-wiring.js'),css=source('app/styles/connected-workspace.css');
  assert.match(viewer,/import \{createNorthMarker,planNorthDeg\} from '\.\.\/render\/north-marker\.mjs';/);
  assert.match(viewer,/const northMarker=createNorthMarker\(stage,\{northDeg:Number\.isFinite\(options\.planNorthDeg\)\?options\.planNorthDeg:0\}\);/,'the approved model: the sheets\' north from the review packet');
  assert.match(viewer,/northMarker\.update\(camera\);telemetry\.presentation\.north=northMarker\.state\(\);/,'turned on every frame drawn');
  assert.match(viewer,/const northMarker=createNorthMarker\(stage,\{northDeg:planNorthDeg\(options\.building\?\.meta\)\}\);/,'the designer\'s model: its building.json north');
  assert.equal((viewer.match(/northMarker\.update\(camera\)/g)||[]).length,2,'both signed-in viewers turn it as they draw');
  assert.match(visitor,/import \{ createNorthMarker, planNorthDeg \} from '\.\.\/render\/north-marker\.mjs';/);
  assert.match(visitor,/guestNorth\.update\(camera,planNorthDeg\(lastBuilding\?\.meta\)\)/,'the visitor\'s: turned on every frame drawn');
  assert.match(css,/\.acs-north-marker\{position:absolute;top:10px;left:10px;width:64px;height:64px;pointer-events:none;z-index:4\}/);
  const workspace=source('app/ui/connected-workspace.mjs');
  assert.ok(workspace.includes('planNorthDeg:packet.plan_north_deg'),'the approved model\'s north comes with its review packet');
  const packet=readFileSync(new URL('../../tools/acs_plan_review_packet.py',import.meta.url),'utf8');
  assert.match(packet,/'plan_north_deg': plan_north_deg\(rev\.model\) or 0,/);
  pass('the approved model, the designer\'s model and the visitor\'s views all draw it, styled from connected-workspace.css');
}
console.log('NORTH MARKER: '+passed+' passed');
