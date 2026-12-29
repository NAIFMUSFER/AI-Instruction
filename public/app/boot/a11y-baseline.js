/* ============================================================
   public/app/boot/a11y-baseline.js — أساس الوصولية — كلاسيكي عمداً كي لا يعتمد على تحميل Three.js
   مُستخرَج من public/index.html بـ tools/frontend_shell.js (F-09/F-11).
   كلاسيكي عمداً: يعمل قبل الوحدات ولا يعتمد على تحميلها.
   ============================================================ */
(function(){
  try{
    /* لوحات العرض وتبادل BIM والتوثيق وجودة العرض: اسم كل لوحة وزرّ إغلاقها
       بالعربية، وما في داخلها ما زال بالإنجليزية فنُعلن لغته هو وحده.
       الجولة الخامسة: مساحة العمل (#acsWorkspace وحوارها وتنبيهاتها) خرجت من
       هذه القائمة — واجهتها عربية، فهي تُعلن lang="ar" بنفسها (وتتبع زرّ
       اللغة)، وتَسِم رموزها الإنجليزية lang="en". وسمُها كلّها بالإنجليزية
       كان يُقرئ كلامها العربي بصوت إنجليزي. */
    var EN=document.querySelectorAll('#rvTitle,#rvBody,.rv-foot,#rvViewBox,#bxTitle,#bxBody,.bx-foot,#dcTitle,#dcBody,.dc-foot,#pqTitle,#pqBody,.pq-foot');
    for(var i=0;i<EN.length;i++) if(!EN[i].getAttribute('lang')) EN[i].setAttribute('lang','en');
    /* حالة aria تتبع أصناف CSS التي تبدّلها المعالِجات القديمة. */
    var sync=function(){
      var t=document.querySelectorAll('.tabs button[role=tab]'),j;
      for(j=0;j<t.length;j++){
        var on=t[j].className.indexOf('active')>=0;
        t[j].setAttribute('aria-selected',on?'true':'false');
        /* Final a11y audit FX-14: one Tab stop for the row, the selected tab. */
        t[j].tabIndex=on?0:-1;
      }
      var c=document.querySelectorAll('#camBar button[aria-pressed]');
      for(j=0;j<c.length;j++)
        c[j].setAttribute('aria-pressed',
          (' '+c[j].className+' ').indexOf(' on ')>=0?'true':'false');
      var p=document.getElementById('panelToggle'),l=document.getElementById('left');
      if(p&&l) p.setAttribute('aria-expanded',
        (' '+l.className+' ').indexOf(' open ')>=0?'true':'false');
    };
    sync();
    /* Final a11y audit FX-14: a screen reader says «tab», so the arrows move between
       the tabs (left is the next one on this right-to-left page), Home and End to the
       ends; the tab reached opens, as a click does. */
    var list=document.querySelector('.tabs[role=tablist]');
    if(list) list.addEventListener('keydown',function(e){
      var tabs=Array.prototype.slice.call(list.querySelectorAll('button[role=tab]')).filter(function(t){return !t.hidden&&t.getClientRects().length>0;});
      var at=tabs.indexOf(document.activeElement),to=-1;
      if(at<0) return;
      var rtl=(getComputedStyle(list).direction||'rtl')==='rtl';
      if(e.key==='ArrowLeft') to=rtl?at+1:at-1;
      else if(e.key==='ArrowRight') to=rtl?at-1:at+1;
      else if(e.key==='Home') to=0;
      else if(e.key==='End') to=tabs.length-1;
      else return;
      e.preventDefault();
      to=(to+tabs.length)%tabs.length;
      tabs[to].focus(); tabs[to].click();
    });
    if(typeof MutationObserver!=='undefined'){
      var mo=new MutationObserver(sync), k;
      var w=document.querySelectorAll('.tabs button[role=tab],#camBar button[aria-pressed]');
      for(k=0;k<w.length;k++) mo.observe(w[k],{attributes:true,attributeFilter:['class']});
      var lp=document.getElementById('left');
      if(lp) mo.observe(lp,{attributes:true,attributeFilter:['class']});
      var nm=document.getElementById('noteModal');
      if(nm) mo.observe(nm,{attributes:true,attributeFilter:['class']});
    }
    /* الحوارات: Escape يغلق، وTab محبوس داخل الحوار، والتركيز يعود لفاتحه.
       مكتوب هنا بلا وحدات حتى يبقى صالحاً في المسار المتدهور. */
    function stops(el){
      var all=el.querySelectorAll('a[href],button,input,select,textarea,summary,[tabindex],[contenteditable="true"]');
      return Array.prototype.filter.call(all,function(item){
        return item.tabIndex>=0&&!item.matches(':disabled')&&!item.closest('[hidden],[inert]')&&
          item.getClientRects().length>0&&getComputedStyle(item).visibility==='visible';
      });
    }
    function trap(el,ev){
      if(ev.defaultPrevented||ev.altKey||ev.ctrlKey||ev.metaKey) return;
      var items=stops(el);
      if(!items.length){ ev.preventDefault(); el.focus(); return; }
      var f=items[0], l=items[items.length-1];
      if(items.indexOf(document.activeElement)<0){ ev.preventDefault(); (ev.shiftKey?l:f).focus(); }
      else if(ev.shiftKey&&document.activeElement===f){ ev.preventDefault(); l.focus(); }
      else if(!ev.shiftKey&&document.activeElement===l){ ev.preventDefault(); f.focus(); }
    }
    // The desktop welcome covers the studio before and after it loads.
    // Phones intentionally dismiss this card when focus moves outside it.
    var intro=document.getElementById('guestIntro');
    if(intro) intro.addEventListener('keydown',function(ev){
      if(ev.key!=='Tab'||ev.defaultPrevented||ev.altKey||ev.ctrlKey||ev.metaKey)return;
      if(window.matchMedia('(min-width: 821px)').matches)return trap(intro,ev);
      // The project bar is hidden until dismissal. Move focus there explicitly
      // once it is ready, instead of waiting for focusout to a hidden control.
      if(!ev.shiftKey&&document.getElementById('guestStart')){
        var links=stops(intro);
        if(document.activeElement===links[links.length-1]){
          ev.preventDefault();document.getElementById('guestIntroClose').click();
        }
      }
    });
    document.addEventListener('click',function(ev){
      var link=ev.target.closest&&ev.target.closest('a.acs-skip');
      if(!link)return;
      var close=document.getElementById('guestIntroClose');
      if(close)close.click();
      if(link.getAttribute('href')==='#left'){
        var left=document.getElementById('left');
        if(!left)return;
        if(window.innerWidth<=820&&window.ACS&&window.ACS.setProjectPanelOpen)window.ACS.setProjectPanelOpen(true);
        left.tabIndex=-1;left.focus();ev.preventDefault();
      }
    },true);
    // Keep the login/registration form in place in standalone browsers. The
    // ordinary link still opens the contact section without dialog support.
    var help=document.getElementById('acsContact'),openHelp=document.getElementById('acsContactOpen');
    var helpBack=document.getElementById('acsContactBack');
    if(help&&openHelp&&helpBack&&typeof help.showModal==='function'){
      openHelp.setAttribute('aria-haspopup','dialog');
      openHelp.addEventListener('click',function(ev){
        if(ev.ctrlKey||ev.metaKey||ev.altKey||ev.shiftKey||ev.button>0)return;
        ev.preventDefault();help.showModal();helpBack.focus();
      });
      helpBack.addEventListener('click',function(){help.close();});
      help.addEventListener('close',function(){if(openHelp.getClientRects().length)openHelp.focus({preventScroll:true});});
      help.addEventListener('keydown',function(ev){if(ev.key==='Tab')trap(help,ev);});
    }
    // Native showModal handles Escape, focus return and the inert background.
    // At either end Tab can still move into the browser toolbar.
    document.addEventListener('keydown',function(ev){
      if(ev.key!=='Tab'||!ev.target.closest)return;
      var sheet=ev.target.closest('dialog[open]');
      if(sheet&&/^guest(Start|Revision|Replace|Plan|Projects)Dialog$/.test(sheet.id)) trap(sheet,ev);
    });
    // The legacy editors open via a CSS class or inline display. Observe their
    // existing lifecycle, including replacement of a form by its preview.
    function editor(id,visible,cancel){
      var el=document.getElementById(id),back=null,opened=false;
      if(!el||typeof MutationObserver==='undefined')return;
      el.tabIndex=-1;
      function update(){
        if(!visible(el)){
          if(opened&&back&&back.isConnected&&!el.contains(back)&&
            (el.contains(document.activeElement)||document.activeElement===document.body)) back.focus();
          opened=false;back=null;
          el.setAttribute('aria-hidden','true');
          return;
        }
        if(!opened){back=document.activeElement;opened=true;}
        el.removeAttribute('aria-hidden');
        if(!el.contains(document.activeElement)||document.activeElement===el){
          var items=stops(el);
          // Avoid initially selecting a destructive or commit button.
          var field=items.find(function(n){return n.matches('input,select,textarea');});
          var dismiss=items.find(function(n){return n.matches(cancel);});
          (field||dismiss||items[0]||el).focus();
        }
      }
      dialog(el,function(){
        var button=el.querySelector(cancel);
        if(button)button.click();
        else el.classList.remove('on');
      });
      update();
      new MutationObserver(update).observe(el,{attributes:true,attributeFilter:['class','style']});
      if(id==='wsModal')new MutationObserver(update).observe(el,{childList:true,subtree:true});
    }
    editor('wsModal',function(el){return el.classList.contains('on');},
      '[data-ws-action="cancel"],[data-ws-action="close"]');
    editor('tracer',function(el){return el.style.display==='flex';},'#trClose');
    function dialog(el, close){
      if(!el) return;
      el.setAttribute('data-acs-dialog','1');
      el.addEventListener('keydown',function(ev){
        if(ev.key==='Escape'){ ev.stopPropagation(); close(); }
        else if(ev.key==='Tab'){ trap(el,ev); }
      });
    }
    var nmEl=document.getElementById('noteModal'), nmBack=null;
    if(nmEl){
      var wasOn=(' '+nmEl.className+' ').indexOf(' on ')>=0;
      dialog(nmEl,function(){ nmEl.className=nmEl.className.replace(/\bon\b/g,''); });
      if(typeof MutationObserver!=='undefined'){
        new MutationObserver(function(){
          var on=(' '+nmEl.className+' ').indexOf(' on ')>=0;
          if(on===wasOn) return;
          wasOn=on;
          nmEl.setAttribute('aria-hidden', on?'false':'true');
          if(on){ nmBack=document.activeElement; }
          else if(nmBack&&nmBack.focus){ var r=nmBack; nmBack=null;
            try{ r.focus(); }catch(e){} }
        }).observe(nmEl,{attributes:true,attributeFilter:['class']});
      }
    }
    var alt=document.getElementById('acsA11yAlt'), altBack=null;
    function altClose(){
      if(!alt) return;
      alt.className=alt.className.replace(/\bon\b/g,'');
      alt.setAttribute('aria-hidden','true');
      if(altBack&&altBack.focus){ var r=altBack; altBack=null; try{ r.focus(); }catch(e){} }
    }
    function altOpen(){
      if(!alt) return;
      altBack=document.activeElement;
      alt.className=alt.className+' on';
      alt.removeAttribute('aria-hidden');
      var c=document.getElementById('acsA11yClose'); if(c) c.focus();
    }
    dialog(alt, altClose);
    var ob=document.getElementById('acsA11yOpen');
    if(ob) ob.addEventListener('click', altOpen);
    // Final a11y audit FX-01: the opener sits in the «العرض» tab, hidden by default, so following
    // the skip link to it found nothing. The skip link opens the description itself.
    var skip=document.querySelector('a.acs-skip[href="#acsA11yOpen"]');
    if(skip&&ob) skip.addEventListener('click', function(e){ e.preventDefault(); ob.click(); });
    var cb=document.getElementById('acsA11yClose');
    if(cb) cb.addEventListener('click', altClose);
    window.ACS=window.ACS||{};
    window.ACS.a11yBaselineReady=true;
  }catch(e){ /* الأساس تحسين لا يجوز أن يكسر الصفحة */ }
})();

