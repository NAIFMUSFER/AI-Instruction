// What step 1 keeps on this device for a project, and how its boxes are filled from it. A project
// is opened, emptied or left through here, so a box can not keep what was typed for another one
// (audit 25 Dec 2026, field_links#4).
//
// What he typed: the description with its own boxes and table, the rooms' boxes, the land's boxes.
export const draftParts=key=>['',':residential',':plot'].map(part=>key+part);
export function hasDraft(key){return draftParts(key).some(k=>{try{return localStorage.getItem(k)!==null;}catch(e){return false;}});}
// With them go the card of the smart reading and the building type chosen for that description.
export function dropDraft(key){for(const k of [...draftParts(key),key+':program',key+':type'])try{localStorage.removeItem(k);}catch(e){}}

const isSelect=node=>node.tagName==='SELECT';
// What the box says before anyone touches it, as the page was written.
function blank(node){
  if(node.type==='checkbox')return node.defaultChecked===true;
  if(isSelect(node)){const options=[...node.options||[]];return (options.find(o=>o.defaultSelected)||options[0]||node).value??'';}
  return node.defaultValue??'';
}
const held=node=>node.type==='checkbox'?node.checked===true:node.value??'';
function put(node,value){
  if(node.type==='checkbox'){node.checked=value===true;return;}
  if(typeof value!=='string')return;
  node.value=value;
  // A choice the list no longer has leaves the list on its first word, not on nothing.
  if(isSelect(node)&&node.options?.length&&node.value!==value)node.value=blank(node);
}
// Every box back to its blank, then to what the draft holds. saved null: the blanks alone.
export function restoreFields($,ids,saved){
  for(const id of ids){const node=$(id);if(!node)continue;put(node,blank(node));if(saved&&typeof saved==='object'&&id in saved)put(node,saved[id]);}
}
// The boxes that hold something other than their blank.
export function typedFields($,ids){return ids.filter(id=>{const node=$(id);return node&&String(held(node)).trim()!==String(blank(node));});}
