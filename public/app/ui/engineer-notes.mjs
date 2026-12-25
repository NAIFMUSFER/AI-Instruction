// The engineer's notes on the 3D studio: «وضع التحديد والتعليق» takes a press on an element, the
// box takes the request, and each note leaves a marker where it was pressed. A visitor exports
// them; a member carries them as text to «تعديل بالكتابة» (ui/member-studio.mjs).
//
// Notes belong to the building they were written on (whole-product audit, 25 December: they stayed,
// with their markers, on whatever opened next, and were sent again with the next edit). show() is
// told of every model that comes on screen: another building or version puts these notes aside with
// their own, brings back what was written on the incoming one, and ends the note mode. A change made
// here to the same building (edited) keeps them.
import * as THREE from 'three';
import { COLOR_SWATCH, swatchClass } from './finish-palette.mjs';

export function createEngineerNotes({scene,camera,layers,floorLabel,roomTitle,applyFinish,colourIn,surfaceIn,exportName,esc,say,execute}){
  const $=id=>document.getElementById(id),markers=new THREE.Group(),kept=new Map(),box=$('noteModal');
  let on=false,notes=[],target=null,point=null,owner=null;
  scene.add(markers);

  function mode(value){
    on=value;
    $('bNoteMode').classList.toggle('active',on);$('cbNote')?.classList.toggle('on',on);
  }
  function mark(note,i){
    const sphere=new THREE.Mesh(new THREE.SphereGeometry(0.22,14,12),new THREE.MeshBasicMaterial({color:0xffb020}));
    const ring=new THREE.Mesh(new THREE.RingGeometry(0.3,0.42,20),
      new THREE.MeshBasicMaterial({color:0xffb020,side:THREE.DoubleSide,transparent:true,opacity:0.7}));
    sphere.name='NOTE|'+i;
    for(const mesh of [sphere,ring])mesh.position.set(...note.p);
    ring.lookAt(camera.position);markers.add(sphere,ring);
  }
  function draw(){
    for(const mesh of [...markers.children]){markers.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}
    notes.forEach(mark);
    const list=$('notesList');list.innerHTML='';
    $('noteCount').textContent=notes.length;
    notes.forEach((n,i)=>{
      const d=document.createElement('div');d.className='noteItem'+(n.done?' done':'');
      d.innerHTML='<span class="del" data-i="'+i+'">✕</span><b>'+esc(n.kind)+'</b> — '+
        esc(n.room)+' ('+esc(n.layer)+')<br><span class="acs-dim-80">'+esc(n.text)+'</span>'+
        (n.done?'<br><span class="ok">✓ نُفّذ فوراً محلياً</span>':'');
      d.querySelector('.del').onclick=()=>{notes.splice(i,1);draw();};
      list.appendChild(d);
    });
    globalThis.window?.ACS?.requestGuestRender?.();
  }
  function open(object,at){
    target=object;point=at.clone();
    const t=(object.userData.tag||'').split('|');
    $('nmTarget').textContent=(layers[t[0]]||t[0])+' · الدور: '+floorLabel(t[1])+' · الغرفة: '+roomTitle(object.userData.tag);
    $('nmText').value='';$('nmColorMsg').textContent='';
    box.classList.add('on');
    setTimeout(()=>$('nmText').focus(),50);
  }
  function save(){
    const text=$('nmText').value.trim();
    if(!text){$('nmText').focus();return;}
    const tag=target.userData.tag||'',t=tag.split('|');
    const note={kind:$('nmKind').value,text,layer:layers[t[0]]||t[0],floor:floorLabel(t[1]),room:roomTitle(tag),
      tag,p:[point.x,point.y,point.z]};
    /* تنفيذ فوري لطلبات اللون — بلا انتظار الخادم */
    let done='';
    const hex=colourIn(text);
    // the member's colour request stays a note, carried to his written edit
    if(hex&&!window.ACS?.memberStudio){
      const surface=surfaceIn(text)||(t[0]==='WALL'?'wall':t[0]==='FLOOR'?'floor':'self');
      done=applyFinish(tag,surface,hex,target);
      note.done=true;note.applied=surface+' '+hex;
    }
    notes.push(note);box.classList.remove('on');draw();
    say(done?('✓ '+done+' — نُفّذ محلياً بلا خادم.')
      :('أُضيفت ملاحظة ('+notes.filter(n=>!n.done).length+' بانتظار التنفيذ). '
         +(window.ACS?.memberStudio?'انقلها إلى «تعديل بالكتابة» في مشروعك لتنفيذها.'
           :window.ACS?.guest?'تنفيذها بالذكاء الاصطناعي يكون من حسابك بعد تسجيل الدخول؛ ويمكنك تصديرها الآن.'
           :'اضغط «تنفيذ التعديلات».')));
  }
  function show(next,edited=false){
    const key=typeof next==='string'?next:JSON.stringify(next);
    if(key===owner)return;
    if(!edited){
      // written on the building that leaves: kept with it (a colour painted here leaves with the paint)
      const left=notes.filter(n=>!n.done);
      if(left.length)kept.set(owner,left);else kept.delete(owner);
      notes=kept.get(key)||[];
      if(on)mode(false);
      box.classList.remove('on');draw();
    }
    owner=key;
  }

  /* لوحة الألوان السريعة داخل النافذة */
  COLOR_SWATCH.forEach(([name,hex],ix)=>{
    const i=document.createElement('i');i.className=swatchClass(ix);i.title=name;i.dataset.hex=hex;
    i.onclick=()=>{$('nmColor').value=hex;
      [...$('nmSwatches').children].forEach(c=>c.classList.remove('on'));i.classList.add('on');};
    $('nmSwatches').appendChild(i);
  });
  document.querySelectorAll('.nm-color .cbtn').forEach(b=>{
    b.onclick=()=>{
      if(!target){$('nmColorMsg').textContent='حدّد عنصراً أولاً.';return;}
      const said=applyFinish(target.userData.tag||'',b.dataset.surface,$('nmColor').value,target);
      $('nmColorMsg').textContent=said;say(said);
    };
  });
  $('nmSave').onclick=save;
  $('nmCancel').onclick=()=>box.classList.remove('on');
  $('bNoteMode').onclick=()=>{
    mode(!on);
    say(on?'وضع التعليق مفعّل — انقر أي عنصر لكتابة طلب تعديل.':'أُوقف وضع التعليق.');
  };
  if($('cbNote'))$('cbNote').onclick=()=>$('bNoteMode').click();
  $('bNotesExport').onclick=()=>{
    if(!notes.length){say('لا توجد ملاحظات.');return;}
    const lines=notes.map((n,i)=>(i+1)+'. ['+n.kind+'] '+n.layer+' · '+n.floor+' · '+n.room+' → '+n.text);
    const blob=new Blob([lines.join('\n')+'\n\n---\nJSON:\n'+JSON.stringify(notes,null,1)],{type:'text/plain;charset=utf-8'});
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);
    a.download=exportName('notes');a.click();
  };
  $('bNotesApply').onclick=async()=>{
    if(!notes.length){say('أضِف ملاحظة واحدة على الأقل.');return;}
    const waiting=notes.filter(n=>!n.done);
    if(!waiting.length){say('✓ كل الملاحظات نُفّذت فوراً محلياً — لا حاجة للخادم.');return;}
    try{say(await execute(waiting));}
    catch(e){say('تعذّر التنفيذ: '+e.message);console.error(e);}
  };
  return {get on(){return on;},open,show,
    list:()=>notes.map(n=>({kind:n.kind,text:n.text,layer:n.layer,floor:n.floor,room:n.room,done:!!n.done}))};
}
