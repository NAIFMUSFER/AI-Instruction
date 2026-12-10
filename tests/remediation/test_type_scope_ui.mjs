// Plan B1: «ما لم نفحصه لهذا النوع» in the signed-in review (public/app/ui/type-scope.mjs).
// The module is imported, not read as text; a minimal DOM stands in for the page.
// Every word it shows comes from the review's "type_scope" (acs_type_scopes.json).
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {notChecked,typeScope} from '../../public/app/ui/type-scope.mjs';

class Node{
  constructor(doc,tag){Object.assign(this,{ownerDocument:doc,tagName:tag.toUpperCase(),children:[],textContent:'',hidden:false,className:''});}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(){this.children=[];}
}
const doc={createElement(tag){return new Node(doc,tag);}};
const host=()=>new Node(doc,'div');

// The review's own payload for a hospital (the server writes it; Python builds it here).
const scope=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c',
  "import json,acs_type_scopes as T;print(json.dumps(T.scope({'meta':{'type':'hospital'}},'',['geometry'])))"],
  {env:{...process.env,PYTHONPATH:fileURLToPath(new URL('../../',import.meta.url))}}).toString());

{
  const el=host();typeScope(el,scope);
  assert.equal(el.hidden,false);
  assert.equal(el.className,'cw-type-scope');
  const [h3,p,ul]=el.children;
  assert.deepEqual([h3.tagName,p.tagName,ul.tagName],['H3','P','UL']);
  assert.equal(h3.textContent,'ما لم نفحصه لهذا النوع');
  assert.equal(p.textContent,'نوع المبنى: مستشفى. هذه البنود تهمّ هذا النوع ولم تفحصها مراجعتنا لهذه النسخة.');
  const items=ul.children.map(li=>li.textContent);
  assert.equal(items.length,scope.rows.length,'a hospital has no row any check covers yet');
  for(const label of ['عرض ممرات نقل الأسرّة','مخارج الطوارئ ومسافة الهروب','الوصول لذوي الإعاقة'])
    assert.ok(items.includes(label+' — غير مفحوص'),label);
  console.log('PASS: a hospital\'s review lists what was not checked, in the review\'s words');
}
{
  // A row whose check ran is not listed; with none left the section hides, and a
  // later version that sends no type_scope clears what an earlier one showed.
  const ran={...scope,rows:scope.rows.map(r=>({...r,status:'CHECKED',status_ar:'مفحوص'}))};
  assert.deepEqual(notChecked(ran),[]);
  const el=host();typeScope(el,scope);typeScope(el,ran);
  assert.equal(el.hidden,true);assert.equal(el.children.length,0);
  typeScope(el,scope);typeScope(el,undefined);
  assert.equal(el.hidden,true);assert.equal(el.children.length,0);
  const mixed={...scope,rows:[{...scope.rows[0],status:'CHECKED',status_ar:'مفحوص'},...scope.rows.slice(1)]};
  typeScope(el,mixed);
  assert.equal(el.children[2].children.length,scope.rows.length-1);
  assert.ok(!el.children[2].children.some(li=>li.textContent.startsWith(scope.rows[0].label_ar)));
  typeScope(null,scope);
  console.log('PASS: checked rows are left out, and nothing to say hides the section');
}
