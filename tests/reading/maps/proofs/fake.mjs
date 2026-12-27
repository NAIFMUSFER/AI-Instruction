// A small fake page, written for these proofs (same idea as the repository's .mjs page tests).
globalThis.Event=class{constructor(type,o={}){this.type=type;this.bubbles=!!o.bubbles;this.isTrusted=!!o.trusted;}preventDefault(){}};
const camel=s=>s.replace(/-(\w)/g,(_,c)=>c.toUpperCase());
export class El{
  constructor(tag){Object.assign(this,{tagName:tag.toUpperCase(),children:[],parent:null,L:{},attrs:{},dataset:{},hidden:false,_t:'',value:'',checked:false,className:'',id:'',type:'',placeholder:'',style:{},open:false});
    const me=this;this.classList={add:(...c)=>{for(const x of c)if(!me.classList.contains(x))me.className=(me.className+' '+x).trim();},remove:(...c)=>{me.className=me.className.split(' ').filter(x=>!c.includes(x)).join(' ');},contains:c=>me.className.split(' ').includes(c),toggle(c,on){on??=!this.contains(c);on?this.add(c):this.remove(c);return on;}};}
  get parentElement(){return this.parent;} get ownerDocument(){return globalThis.document;}
  get textContent(){return this._t+this.children.map(c=>c.textContent).join('');} set textContent(t){this._t=String(t);this.children=[];}
  get options(){return this.children.filter(c=>c.tagName==='OPTION');}
  get nextElementSibling(){const l=this.parent?.children||[];return l[l.indexOf(this)+1]||null;} get previousElementSibling(){const l=this.parent?.children||[];return l[l.indexOf(this)-1]||null;}
  _own(n){if(!(n instanceof El)){const t=new El('span');t._t=String(n);n=t;}n.parent?.children.splice(n.parent.children.indexOf(n),1);return n;}
  append(...ns){for(let n of ns){n=this._own(n);n.parent=this;this.children.push(n);}} prepend(...ns){for(let n of ns.reverse()){n=this._own(n);n.parent=this;this.children.unshift(n);}}
  after(...ns){const l=this.parent.children;for(let n of ns.reverse()){n=this._own(n);n.parent=this.parent;l.splice(l.indexOf(this)+1,0,n);}} before(...ns){const l=this.parent.children;for(let n of ns){n=this._own(n);n.parent=this.parent;l.splice(l.indexOf(this),0,n);}}
  remove(){this.parent?.children.splice(this.parent.children.indexOf(this),1);this.parent=null;} replaceChildren(...ns){for(const c of this.children)c.parent=null;this.children=[];this._t='';this.append(...ns);}
  setAttribute(k,v){this.attrs[k]=String(v);} getAttribute(k){return this.attrs[k]??null;} removeAttribute(k){delete this.attrs[k];} toggleAttribute(k,on){if(on)this.attrs[k]='';else delete this.attrs[k];}
  addEventListener(k,f){(this.L[k]||=[]).push(f);} removeEventListener(){}
  dispatchEvent(e){e.target??=this;for(let n=this;n;n=n.parent){e.currentTarget=n;for(const f of n.L[e.type]||[])f(e);if(!e.bubbles)break;}return true;}
  click(){this.dispatchEvent(new Event('click',{bubbles:true}));} focus(){} blur(){} scrollIntoView(){} setSelectionRange(){} contains(n){for(;n;n=n.parent)if(n===this)return true;return false;}
  one(s){const m=/^([a-z]+[1-6]?)?((?:#[\w-]+|\.[\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?)*)$/.exec(s);if(!m)return false;if(m[1]&&this.tagName!==m[1].toUpperCase())return false;
    for(const p of m[2].match(/#[\w-]+|\.[\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?/g)||[]){if(p[0]==='#'){if(this.id!==p.slice(1))return false;}else if(p[0]==='.'){if(!this.classList.contains(p.slice(1)))return false;}
      else if(p[0]==='['){const a=/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/.exec(p);const v=a[1].startsWith('data-')?this.dataset[camel(a[1].slice(5))]:this.attrs[a[1]]??(a[1]==='for'?this.htmlFor:this[a[1]]);if(a[2]===undefined?v===undefined:String(v)!==a[2])return false;}else if(p===':checked'){if(!this.checked)return false;}else return false;}return true;}
  matches(sel){return sel.split(',').some(s=>{const parts=s.trim().split(/\s+/);if(!this.one(parts.at(-1)))return false;let n=this.parent;for(let i=parts.length-2;i>=0;i--){if(parts[i]==='>')continue;while(n&&!n.one(parts[i]))n=n.parent;if(!n)return false;n=n.parent;}return true;});}
  closest(s){for(let n=this;n;n=n.parent)if(n.matches(s))return n;return null;} *walk(){for(const c of this.children){yield c;yield* c.walk();}}
  querySelector(s){for(const n of this.walk())if(n.matches(s))return n;return null;} querySelectorAll(s){return [...this.walk()].filter(n=>n.matches(s));}
}
globalThis.document={createElement:t=>new El(t),createTextNode:t=>{const e=new El('span');e._t=t;return e;},activeElement:null};
export const store=new Map();globalThis.localStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
export function page(){
  const root=new El('section'),form=new El('form');form.id='cwBriefForm';root.append(form);const node=(t,id,p=form)=>{const n=new El(t);n.id=id;p.append(n);return n;};
  const l=new El('label');l.htmlFor='cwBrief';form.append(l);node('select','cwType');node('textarea','cwBrief');
  for(const v of ['residential','office','warehouse','hotel','school','clinic','retail','restaurant']){const o=new El('option');o.value=v;o._t=v;form.querySelector('#cwType').append(o);}
  const row=new El('div');row.className='cw-fields';form.append(row);for(const id of ['cwWidth','cwDepth','cwLevels'])node('input',id,row);
  for(const id of ['cwUnits','cwUnitsScope','cwCity','cwConfirmed','cwAddRequirement','cwBedrooms','cwBathrooms'])node('input',id);node('tbody','cwRequirements');
  const $=id=>root.querySelector('#'+id);$('cwType').value='residential';$('cwUnitsScope').value='total';return {root,$,type(text){$('cwBrief').value=text;$('cwBrief').dispatchEvent(new Event('input',{bubbles:true}));}};
}
// innerHTML, enough for the modules' own templates.
const VOID=new Set(['input','br','img','hr']);
Object.defineProperty(El.prototype,'innerHTML',{set(html){this.replaceChildren();let at=this;for(const m of String(html).matchAll(/<\/([\w-]+)>|<([\w-]+)((?:\s+[\w-]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/g)){
  if(m[4]){if(m[4].trim()){const t=new El('span');t._t=m[4];t.isText=true;at.append(t);}continue;}
  if(m[1]){for(let n=at;n&&n!==this;n=n.parent)if(n.tagName===m[1].toUpperCase()){at=n.parent;break;}continue;}
  const n=new El(m[2]);for(const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)){const [,k,v='']=a;if(k==='id')n.id=v;else if(k==='class')n.className=v;else if(k==='value')n.value=v;else if(k==='type')n.type=v;else if(k==='hidden')n.hidden=true;else if(k==='placeholder')n.placeholder=v;else if(k==='for')n.htmlFor=v;else if(k.startsWith('data-'))n.dataset[camel(k.slice(5))]=v;else n.attrs[k]=v;}
  at.append(n);if(!VOID.has(m[2]))at=n;}
  for(const s of this.querySelectorAll('select')){const o=s.querySelector('option');if(o&&!s.value)s.value=o.value;}},get(){return this.textContent;}});
