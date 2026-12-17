// «ما لم نفحصه لهذا النوع» in the signed-in workspace's review (plan B1, gap G-01).
// Kept apart from connected-workspace.mjs (its size cap) and imported by it and by
// its unit test. Every word comes from the review (acs_type_scopes.json through
// acs_plan_review.review's "type_scope"); none is written here.

// The rows the review did not check, as the server sent them.
export function notChecked(scope){
  const rows=Array.isArray(scope?.rows)?scope.rows:[];
  return rows.filter(r=>r&&r.status==='NOT_CHECKED'&&typeof r.label_ar==='string'&&r.label_ar);
}

// Fill ``host`` with the section, or hide it when there is nothing to say. A type ACS has
// no check of its own for is said first, «لا توجد فحوص خاصة بهذا النوع» (D1-17). The
// review's access line, «لم تُفحص متطلبات ذوي الإعاقة», closes it on every type (D1-18,
// FB-09); a div, so the section's paragraphs stay the type line and the none line.
export function typeScope(host,scope){
  if(!host)return;
  const rows=notChecked(scope);
  const none=typeof scope?.no_type_checks_ar==='string'?scope.no_type_checks_ar:'';
  const access=typeof scope?.access_ar==='string'?scope.access_ar:'';
  host.className='cw-type-scope';
  host.replaceChildren();
  host.hidden=!rows.length&&!none&&!access;
  if(host.hidden)return;
  const doc=host.ownerDocument||globalThis.document;
  const add=(tag,text,parent=host)=>{const el=doc.createElement(tag);el.textContent=text;parent.append(el);return el;};
  add('h3',String(scope.title_ar||''));
  if(none)add('p',none).className='cw-type-scope-none';
  if(scope.line_ar&&rows.length)add('p',String(scope.line_ar));
  if(rows.length){
    const list=add('ul','');
    for(const r of rows)add('li',r.label_ar+(r.status_ar?' — '+r.status_ar:''),list);
  }
  if(access)add('div',access).className='cw-type-scope-access';
}
