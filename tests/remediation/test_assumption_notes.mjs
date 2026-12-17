// D3-02 (FB-21): a note the AI wrote in another language reaches the owner. The server
// sends it apart («assumptions_other_language», acs_plan_bridge.owner_notes) with a count
// line in the shown list; the review card (public/app/ui/assumption-notes.mjs) opens the
// notes from that line, as written, each marked untranslated.
import assert from 'node:assert/strict';
import {HIDE_OTHER,OTHER_LANGUAGE_LINE,SHOW_OTHER,UNTRANSLATED,fillAssumptions,syncMore} from '../../public/app/ui/assumption-notes.mjs';

// A small document: elements with children, text, attributes and click listeners.
const doc={createElement(tag){
  const node={tagName:tag.toUpperCase(),children:[],hidden:false,className:'',attrs:{},listeners:{},ownerDocument:doc,_text:'',
    get textContent(){return this._text+this.children.map(c=>c.textContent).join('');},
    set textContent(v){this._text=String(v);this.children=[];},
    append(...nodes){this.children.push(...nodes);},
    replaceChildren(...nodes){this._text='';this.children=[...nodes];},
    setAttribute(k,v){this.attrs[k]=String(v);},getAttribute(k){return this.attrs[k]??null;},
    addEventListener(type,fn){(this.listeners[type]??=[]).push(fn);},
    click(){for(const fn of this.listeners.click||[])fn();},
    classList:{contains:()=>false}};
  return node;
}};
const all=(node,pick)=>[...(pick(node)?[node]:[]),...node.children.flatMap(c=>all(c,pick))];

// The server's count line for four notes (test_owner_assumptions_arabic.py holds the server to it).
const COUNT='كتب الذكاء الاصطناعي 4 ملاحظات بلغة غير العربية أو برموز هندسية، ولم نترجمها.';
const OTHER=['dining area sized ~4×5 m per user-noted assumption (مقلط), adjustable',
  'floor_height 3.6 m and wall_h 3.0 m, wall_t 0.2 m assumed pending structural confirmation',
  'Only 3 bathrooms total on the upper floor; no separate shared bath for the other 3 bedrooms',
  'ground and upper corridors added only as circulation backbone, not client-named rooms'];
const SHOWN=['افتراض: ارتداد أمامي 4 م؛ عدّله حسب اشتراطات أمانة منطقتك.',
  'قرار للمالك: Only 2 parking stalls fit in the front setback',
  'ارتفاع الدور 3.6 م، وارتفاع الجدار 3 م وسماكته 0.2 م قيم أولية للمراجعة.',COUNT];
const said=text=>'«'+text+'»';      // stands for the page's ownerText

assert.ok(OTHER_LANGUAGE_LINE.test(COUNT),'the page knows the server\'s count line');

{
  const list=doc.createElement('ul');
  assert.equal(fillAssumptions(list,{planning_assumptions:SHOWN,assumptions_other_language:OTHER},said),4);
  assert.equal(list.children.length,4,'one line per shown note; the notes in another language sit under their count line');
  assert.deepEqual(list.children.slice(0,3).map(li=>li.textContent),SHOWN.slice(0,3).map(said),'every other line reads as ownerText says it');
  const line=list.children[3];
  assert.equal(line.className,'cw-other-notes');
  const [button]=all(line,n=>n.tagName==='BUTTON'),[hidden]=all(line,n=>n.tagName==='UL');
  assert.ok(line.textContent.startsWith(COUNT),'the count line is said as the server wrote it');
  assert.equal(button.textContent,SHOW_OTHER);assert.equal(button.getAttribute('aria-expanded'),'false');
  assert.equal(hidden.hidden,true,'closed until he asks');
  assert.deepEqual(hidden.children.map(li=>li.textContent),OTHER.map(text=>UNTRANSLATED+text),
    'every note is there, as written, marked untranslated: none is lost');
  assert.deepEqual(hidden.children.map(li=>all(li,n=>n.tagName==='BDI')[0].textContent),OTHER,'each in its own direction');
  button.click();
  assert.equal(hidden.hidden,false,'the button opens the hidden lines');
  assert.equal(button.textContent,HIDE_OTHER);assert.equal(button.getAttribute('aria-expanded'),'true');
  button.click();
  assert.equal(hidden.hidden,true);assert.equal(button.textContent,SHOW_OTHER);
  console.log('PASS: the count line opens the notes written in another language, each as written and marked untranslated');
}

{
  // A command's answer without the list (an older server): the count line is a plain line.
  const list=doc.createElement('ul');
  fillAssumptions(list,{planning_assumptions:[COUNT]},said);
  assert.equal(list.children[0].textContent,said(COUNT));
  assert.equal(all(list,n=>n.tagName==='BUTTON').length,0);
  // No assumptions: the card is told it has nothing to show.
  assert.equal(fillAssumptions(list,{},said),0);assert.equal(list.children.length,0);
  console.log('PASS: without the list the count line is plain, and an empty state shows no line');
}

{
  const card={classList:{contains:name=>name==='cw-open'&&card.open}},more=doc.createElement('button'),list=doc.createElement('ul');
  list.replaceChildren(...[1,2,3,4].map(()=>doc.createElement('li')));
  card.open=false;syncMore(card,more,list);
  assert.deepEqual([more.hidden,more.textContent,more.getAttribute('aria-expanded')],[false,'عرض كل الافتراضات (4)','false']);
  card.open=true;syncMore(card,more,list);
  assert.deepEqual([more.textContent,more.getAttribute('aria-expanded')],['عرض أقل','true']);
  list.replaceChildren(doc.createElement('li'));syncMore(card,more,list);
  assert.equal(more.hidden,true,'three lines or fewer need no button');
  console.log('PASS: «عرض كل الافتراضات» counts the card\'s lines as before');
}
