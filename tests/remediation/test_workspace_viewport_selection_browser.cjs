'use strict';
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const {chromium, webkit} = require('playwright');

const ROOT = path.resolve(__dirname, '../../public');
let checks = 0;
function ok(name, value){ assert.ok(value, name); checks++; console.log('PASS '+name); }

const HARNESS = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'none'; img-src 'none'; object-src 'none'; base-uri 'none'"><link rel="stylesheet" href="/harness.css"></head><body><canvas id="c" width="800" height="600"></canvas><div id="acsLiveRegion" role="status"></div><script type="module" src="/harness.mjs"></script></body></html>`;
const CSS = `html,body{margin:0}#c{display:block;width:100vw;height:80vh}#acsLiveRegion{min-height:20px}`;
const JS = `
import {installWorkspaceViewportSelection} from '/app/ui/workspace-viewport-selection.js';
class Vector2 { constructor(){this.x=0;this.y=0;} }
class Raycaster { setFromCamera(){} intersectObject(){if(window.__hits)return window.__hits;return window.__hitMesh ? [{object:window.__hitMesh}] : [];} }
class BoxHelper { constructor(mesh,color){this.source=mesh;this.color=color;this.name='';this.userData={};this.geometry={dispose(){}};this.material={dispose(){}};} }
const THREE={Vector2,Raycaster,BoxHelper};
const canvas=document.getElementById('c');
canvas.getBoundingClientRect=()=>({left:0,top:0,width:800,height:600,right:800,bottom:600});
const make=(name,userData={})=>({name,userData,isMesh:true,visible:true,parent:null,children:[]});
const wall=make('WALL|F0|majlis|wN0'), floor=make('FLOOR|F0|majlis'), door=make('DOOR|F0|majlis|0'), upper=make('WALL|F1|bed1|wN0');
const visual=make('VISUAL|ARCHITECTURE|x',{acs_visual_only:true});
const meshes=[wall,floor,door,upper,visual];
const root={visible:true,children:meshes,traverse(fn){fn(this);meshes.forEach(m=>{m.parent=this;fn(m);});}};
const building={meta:{name:'browser fixture'},levels:[{index:0,template:'ground'},{index:1,template:'upper'}],floors:{ground:{rooms:[{id:'majlis',rect:[0,0,6,5],doors:[{id:'door_guest'}],windows:[]}]},upper:{rooms:[{id:'bed1',rect:[0,0,4,4],doors:[],windows:[]}]}}};
window.__fixture={building,meshes,wall,floor,door,upper,visual,before:JSON.stringify(building)};
window.__scene={items:[],add(x){this.items.push(x)},remove(x){this.items=this.items.filter(y=>y!==x)}};
window.__openCount=0;
window.ACS={};
async function openWorkspace(){window.__openCount++; if(!window.ACS.workspace){window.ACS.workspace={selected:null,opened:false,select(id){this.selected=id;if(window.__ACS_ON_SELECT)window.__ACS_ON_SELECT(id);return id;},open(){this.opened=true;},project(){return {building_id:'bld_0'}}};} window.ACS.workspace.open(); return true;}
window.__hitMesh=door;
window.__bridge=installWorkspaceViewportSelection({THREE,renderer:{domElement:canvas},scene:window.__scene,late:{model:root,camera:{},lastBuilding:building},openWorkspace});
`;

(async()=>{
  const server=http.createServer((req,res)=>{
    try{
      const u=new URL(req.url,'http://localhost');
      if(u.pathname==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(HARNESS);}
      if(u.pathname==='/harness.css'){res.writeHead(200,{'Content-Type':'text/css; charset=utf-8'});return res.end(CSS);}
      if(u.pathname==='/harness.mjs'){res.writeHead(200,{'Content-Type':'text/javascript; charset=utf-8'});return res.end(JS);}
      const file=path.resolve(ROOT,'.'+decodeURIComponent(u.pathname));
      if(!file.startsWith(ROOT+path.sep)||!fs.existsSync(file)){res.writeHead(404);return res.end();}
      res.writeHead(200,{'Content-Type':'text/javascript; charset=utf-8'});fs.createReadStream(file).pipe(res);
    }catch(e){res.writeHead(400);res.end();}
  });
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const base='http://127.0.0.1:'+server.address().port;
  try{
    for(const [name,engine] of [['chromium',chromium],['webkit',webkit]]){
      const browser=await engine.launch({headless:true});
      try{
        const page=await browser.newPage({viewport:{width:393,height:852}});
        const errors=[]; page.on('pageerror',e=>errors.push(String(e)));
        await page.goto(base+'/');
        await page.waitForFunction(()=>window.__bridge&&window.__bridge.installed===true);
        ok(name+' bridge installs on mobile viewport',await page.evaluate(()=>window.__bridge.installed===true));
        const box=await page.locator('#c').boundingBox();
        ok(name+' canvas has a real hit target',!!box&&box.width>100&&box.height>100);

        // Use Playwright's real input pipeline instead of synthetic PointerEvents.
        // WebKit/Chromium then supply the same primary-pointer/button semantics a user click has.
        await page.mouse.click(box.x+100,box.y+100);
        await page.waitForFunction(()=>window.ACS.workspace&&window.ACS.workspace.selected==='door_guest');
        const doorState=await page.evaluate(()=>({openCount:window.__openCount,opened:window.ACS.workspace&&window.ACS.workspace.opened,selected:window.ACS.workspace&&window.ACS.workspace.selected}));
        console.log('DOOR_STATE '+name+' '+JSON.stringify(doorState));
        ok(name+' exact door click opens existing workspace and selects canonical door',doorState.openCount===1&&doorState.opened===true&&doorState.selected==='door_guest');
        ok(name+' selection writes an accessible status without changing model',await page.evaluate(()=>document.getElementById('acsLiveRegion').textContent.includes('door_guest')&&JSON.stringify(window.__fixture.building)===window.__fixture.before));
        ok(name+' selection highlight is presentation-only outside canonical model',await page.evaluate(()=>window.__scene.items.length===1&&window.__scene.items[0].userData.presentation_context===true&&window.__scene.items[0].source===window.__fixture.door));

        await page.evaluate(()=>{window.__hitMesh=window.__fixture.wall;});
        await page.mouse.move(box.x+100,box.y+100);
        await page.mouse.down();
        await page.mouse.move(box.x+140,box.y+130,{steps:3});
        await page.mouse.up();
        ok(name+' orbit-like drag does not become an engineering selection',await page.evaluate(()=>window.ACS.workspace.selected==='door_guest'));

        await page.mouse.click(box.x+120,box.y+120);
        await page.waitForFunction(()=>window.ACS.workspace.selected==='bld_0.ground.majlis');
        ok(name+' derived wall click selects owning canonical space honestly',await page.evaluate(()=>window.ACS.workspace.selected==='bld_0.ground.majlis'&&document.getElementById('acsLiveRegion').textContent.includes('جزء مشتق')));
        ok(name+' owning-space highlight finds wall/floor only, not opening',await page.evaluate(()=>window.__scene.items.length===2&&window.__scene.items.every(h=>/^(WALL|FLOOR)\|F0\|majlis/.test(h.source.name))));

        await page.evaluate(()=>window.ACS.workspace.select('bld_0.upper.bed1'));
        ok(name+' tree/inspector selection drives the same viewport highlight identity',await page.evaluate(()=>window.__scene.items.length===1&&window.__scene.items[0].source===window.__fixture.upper));

        const slab = await page.evaluate(async()=>{
          const top={object:{name:'FLOOR|F1|slab|9',parent:{worldToLocal:({x,z})=>({x:x-10,z})}},
                     point:{clone:()=>({x:12,z:2})},face:{normal:{y:1}}};
          window.__hits=[top,{object:window.__fixture.door}];
          window.ACS.guest=true;
          let card;
          window.ACS.guestRoomCard={show:(selection,actions)=>{card={selection,actions};return true;}};
          await window.__bridge.hitAt(50,50);
          window.ACS.workspace.selected=null;
          await card.actions.openInspector();
          const inspected=window.ACS.workspace.selected;
          top.point.clone=()=>({x:15,z:2});
          const gap=await window.__bridge.hitAt(50,50);
          top.face.normal.y=-1;
          top.point.clone=()=>({x:12,z:2});
          const underside=await window.__bridge.hitAt(50,50);
          delete window.__hits;window.ACS.guest=false;
          return {inspected,space:card.selection.room_id,level:card.selection.level_index,gap,underside};
        });
        ok(name+' upper slab opens its bedroom card and inspector',slab.inspected==='bld_0.upper.bed1'&&slab.level===1&&slab.space==='bed1');
        ok(name+' a slab gap or underside cannot select the downstairs door',slab.gap===null&&slab.underside===null);
        await page.evaluate(()=>{window.__hitMesh=window.__fixture.visual;});
        const visualResult=await page.evaluate(()=>window.__bridge.hitAt(50,50));
        ok(name+' visual-only hit fails closed',visualResult===null);
        ok(name+' canonical model remains byte-identical through all selection paths',await page.evaluate(()=>JSON.stringify(window.__fixture.building)===window.__fixture.before));
        ok(name+' no browser script errors',errors.length===0);
        await page.close();
      } finally { await browser.close(); }
    }
    console.log(`WORKSPACE VIEWPORT BROWSER: ${checks} assertions passed in Chromium + WebKit.`);
  } finally { await new Promise(r=>server.close(r)); }
})().catch(e=>{console.error(e);process.exitCode=1;});
