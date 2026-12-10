import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Audit FA-06, PERF-05 and UX3D-07: every open of the designer's model and every download fetched
// the file again through the server, base64 in JSON (up to 40 MB). The page now keeps the files it
// fetched, by job and file, sharing a request already on its way. It keeps the most recent ones,
// up to 64 MB, does not keep a failed fetch, and forgets them all on «خروج».
const source=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const s0=source.indexOf('// Audit FA-06/PERF-05'),s1=source.indexOf('\n// Launch audit (the approved model furnished)',s0);
assert.ok(s0>0&&s1>s0,'the designer file cache is found');
const cache=(keep)=>{
  const asked=[];let fail=false;
  const ctx=vm.createContext({Map,String,
    api:async body=>{asked.push(body.job_id+'/'+body.file_id);await null;if(fail)throw new Error('503');
      return {name:body.file_id,data_base64:'x'.repeat(body.file_id==='big'?keep+1:keep/4)};}});
  vm.runInContext(source.slice(s0,s1).replace('64*1048576',String(keep))+';globalThis.t={designerFile,designerFiles};',ctx);
  return {...ctx.t,asked,fails:v=>{fail=v;}};
};

{
  const t=cache(64*1048576);
  const first=await t.designerFile('job-1','glb');
  const again=await t.designerFile('job-1','glb');
  assert.equal(again,first,'the same answer');
  assert.deepEqual(t.asked,['job-1/glb'],'one request for two opens');
  const [a,b]=await Promise.all([t.designerFile('job-1','report'),t.designerFile('job-1','report')]);
  assert.equal(a,b);
  assert.deepEqual(t.asked,['job-1/glb','job-1/report'],'two at once share one request');
  await t.designerFile('job-2','glb');
  assert.deepEqual(t.asked.at(-1),'job-2/glb','another job is its own file');
  console.log('PASS: a designer file fetched once is not fetched again on the next open or download');
}

{
  const t=cache(64*1048576);
  t.fails(true);
  await assert.rejects(t.designerFile('job-1','glb'),/503/);
  assert.equal(t.designerFiles.size,0,'a failed fetch is not kept');
  t.fails(false);
  assert.equal((await t.designerFile('job-1','glb')).name,'glb');
  assert.deepEqual(t.asked,['job-1/glb','job-1/glb'],'the next open asks again');
  console.log('PASS: a fetch that failed is asked again, not kept');
}

{
  const keep=400,t=cache(keep);   // each answer is keep/4 long
  for(const f of ['a','b','c','d'])await t.designerFile('job-1',f);
  assert.deepEqual([...t.designerFiles.keys()],['job-1/a','job-1/b','job-1/c','job-1/d'],'four fit');
  await t.designerFile('job-1','a');            // used again: now the latest
  await t.designerFile('job-1','e');
  assert.deepEqual([...t.designerFiles.keys()],['job-1/c','job-1/d','job-1/a','job-1/e'],'the least recent goes first');
  await t.designerFile('job-1','big');
  assert.ok(!t.designerFiles.has('job-1/big'),'a file larger than the whole budget is not kept');
  assert.equal(t.designerFiles.size,4,'and pushes nothing else out');
  console.log('PASS: the page keeps the most recent designer files, up to its budget');
}

{
  const logout=source.slice(source.indexOf("$('cwLogout').addEventListener('click'"));
  assert.ok(/^[^\n]*designerFiles\.clear\(\)/.test(logout),'«خروج» forgets the kept files');
  for(const call of ['designerFile(job,glb.file_id)','await designerFile(job,file.file_id)','const fetchFile=f=>designerFile(job,f.file_id);'])
    assert.ok(source.includes(call),'fetched through the cache: '+call);
  assert.equal((source.match(/action:'designer_file'/g)||[]).length,1,'no designer file is fetched around it');
  console.log('PASS: the model, building.json, the report and downloads go through the cache; «خروج» empties it');
}
