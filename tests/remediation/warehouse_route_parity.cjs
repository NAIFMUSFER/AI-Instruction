'use strict';
// Review 06: the shipped JS side of the handling-route parity check
// (tests/remediation/test_warehouse_planning.py, class HandlingRoute). Runs the
// shipped viewer.js in a Node vm; never reimplements the route here.
// stdin:  {"cases":[{"id","brief":[text,w,d,opt]} | {"id","rooms":[...],"lane_m","wall_t"}]}
// stdout: [{"id","building"?,"route"}] — a brief's building with the route its
//         generator measured; a layout's route measured by whHandlingRoute.
const fs=require('node:fs'),vm=require('node:vm');
const APP=require('../lib/app_source.js');
const ctx={structuredClone,TextEncoder};vm.createContext(ctx);
vm.runInContext(APP.nodeBundle(['core/stairs.mjs','core/context-details.mjs','core/viewer.js','core/standards.js','core/disciplines.js']),ctx);
const request=JSON.parse(fs.readFileSync(0,'utf8'));
const out=request.cases.map(c=>{
  ctx.__case=c;
  if(c.brief){
    const building=JSON.parse(JSON.stringify(vm.runInContext('warehouseFromText(__case.brief[0],__case.brief[1],__case.brief[2],__case.brief[3]||{}).building',ctx)));
    return {id:c.id,building,route:building.meta.acs_warehouse.handling_route};
  }
  return {id:c.id,route:JSON.parse(JSON.stringify(vm.runInContext('whHandlingRoute(__case.rooms,{lane_m:__case.lane_m,wall_t:__case.wall_t})',ctx)))};
});
process.stdout.write(JSON.stringify(out));
