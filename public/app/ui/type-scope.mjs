// «ما لم نفحصه لهذا النوع» in the signed-in workspace's review (plan B1, gap G-01).
// Kept apart from connected-workspace.mjs (its size cap) and imported by it and by
// its unit test. Every word comes from the review (acs_type_scopes.json through
// acs_plan_review.review's "type_scope"); none is written here.

// The rows the review did not check, as the server sent them.
export function notChecked(scope){
  const rows=Array.isArray(scope?.rows)?scope.rows:[];
  return rows.filter(r=>r&&r.status==='NOT_CHECKED'&&typeof r.label_ar==='string'&&r.label_ar);
}

// Fill ``host`` with the section, or hide it when there is nothing to say.
export function typeScope(host,scope){
  if(!host)return;
  const rows=notChecked(scope);
  host.className='cw-type-scope';
  host.replaceChildren();
  host.hidden=!rows.length;
  if(!rows.length)return;
  const doc=host.ownerDocument||globalThis.document;
  const add=(tag,text,parent=host)=>{const el=doc.createElement(tag);el.textContent=text;parent.append(el);return el;};
  add('h3',String(scope.title_ar||''));
  if(scope.line_ar)add('p',String(scope.line_ar));
  const list=add('ul','');
  for(const r of rows)add('li',r.label_ar+(r.status_ar?' — '+r.status_ar:''),list);
}
