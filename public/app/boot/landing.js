/* ============================================================
   public/app/boot/landing.js — what a visitor's phone draws first (FM-5).
   Final QA 2026-12-08: on a slow phone the page drew the sign-in card (~2 s),
   then nothing for 4–5 s, then a loading card; the landing (the villa, what ACS
   does, the way in without an account) came only with the 3D studio, 18–20 s in.
   This classic script runs in <head>, before the body is drawn, and decides from
   the address and the names of the keys in storage only:
     html.acs-guest-boot — the page opens as a visitor's (the rule of
       engine-guard.js guestEntry, which corrects the class when it runs): the
       sign-in card is not drawn for a visitor;
     html.acs-landing    — a visitor's first visit to «/» (the rule of
       guest-workspace.js introCard): the landing written in index.html
       (#guestIntro) is drawn at once by app.css, and its picture is fetched first.
   Until the studio takes the landing over (guest-workspace.js introCard calls
   ACS_LANDING.adopt()), its buttons work from here: the card closes, and what was
   asked («ارسم مسودتي», «تجوّل في الفيلا التجريبية») is done when the studio opens, with
   the words he wrote in the card's box (owner 2 January 2027).
   Until the studio has those words, this file keeps them: with the page (a reload, or Back) and with
   any link that leaves it (the account, the prices, the waiting page's own ways on).
   ============================================================ */
(function(){
  "use strict";
  var html=document.documentElement;
  // The same key names as engine-guard.js and guest-workspace.js (test_landing_boot.mjs).
  var SESSION_KEY="acs_supabase_session_v1",RECOVERY_KEY="acs_password_recovery_v1";
  var INTRO_KEY="acs_intro_seen_v3",INTRO_LEFT="acs_intro_left_v2",PROJECT_HINT="acs_guest_has_project_v2";
  // ... and as ui/guest-brief-transfer.mjs, which carries a description to an account.
  var CARRY_KEY="acs_carry_brief",CARRY_ORIGIN="acs_carry_origin",USED_KEY="acs_first_used";
  function hasKey(key){try{for(var i=0;i<localStorage.length;i++)if(localStorage.key(i)===key)return true;}catch(e){}return false;}
  function stored(key){try{return localStorage.getItem(key);}catch(e){return null;}}
  function leftThisVisit(){try{return sessionStorage.getItem(INTRO_LEFT)==="1";}catch(e){return false;}}
  function leave(){try{localStorage.setItem(INTRO_KEY,"1");}catch(e){}try{sessionStorage.setItem(INTRO_LEFT,"1");}catch(e){}forget();}
  // «الرئيسية» on the site's other pages is «/?intro=1»: always the first page. Once it is left,
  // the address stops asking for it, so a reload returns to the studio.
  function forget(){
    try{
      var u=new URL(location.href);if(!u.searchParams.has("intro"))return;
      u.searchParams.delete("intro");history.replaceState(history.state,"",u.pathname+u.search+u.hash);
    }catch(e){}
  }
  var query,hash;
  try{query=new URLSearchParams(location.search||"");hash=new URLSearchParams((location.hash||"").slice(1));}catch(e){return;}
  var local=["127.0.0.1","localhost","::1","[::1]"].indexOf(location.hostname)>=0;
  var callback=query.has("code")||query.has("error")||hash.has("refresh_token")||hash.has("access_token")||hash.has("error");
  // A signed-in customer's model tools (?studio=1) are left to engine-guard.js.
  var guest=query.get("guest")==="1"||(!callback&&query.get("signin")!=="1"&&query.get("studio")!=="1"
    &&!local&&!hasKey(SESSION_KEY)&&!hasKey(RECOVERY_KEY));
  // Shared campaign links are home visits. Ignore *only* attribution keys,
  // never a deep link, project ID, member session or authentication callback.
  var keys=0;query.forEach(function(_,key){
    if(!/^(?:utm_[a-z0-9_]+|gclid|fbclid|msclkid|ttclid|wbraid|gbraid)$/i.test(key))keys++;
  });
  var preview=query.get("intro")==="1";
  var landing=guest&&(preview||(!keys&&!leftThisVisit()&&!(stored(INTRO_KEY)&&stored(PROJECT_HINT)!=="0")));
  if(guest)html.classList.add("acs-guest-boot");
  var state=window.ACS_LANDING={hasRoute:keys>0,pending:null,words:"",old:false,carry:carry,keep:keep,used:used,say:say,swap:swap,forget:forget,adopt:function(){}};
  // A picture that does not arrive leaves the words and the actions, not a hole (before
  // the studio opens too: an error event is not kept for a listener added later).
  document.addEventListener("error",function(e){
    var t=e.target,gallery=t&&t.tagName==="IMG"&&t.closest?t.closest("#guestIntro .guest-intro-gallery"):null;
    if(gallery)gallery.hidden=true;
  },true);
  if(guest)document.addEventListener("click",onLink);
  var kept=guest?keptHere():null;
  if(landing&&kept&&kept.old)kept=null;
  var brought=kept?kept.text:landing?takeCarried():"";   // one way in: what this page kept, else what a link took
  if(!landing){
    // Opened again before the studio took his words: it does now what he had pressed.
    if(kept){state.words=kept.text.trim();state.pending=kept.action||"close";state.old=kept.old;}
    // Not this visit: the card index.html writes is not left, hidden, in the page (the
    // studio, when it opens, finds none; a member's model tools never look for it).
    document.addEventListener("readystatechange",function drop(){
      if(document.readyState==="loading")return;
      document.removeEventListener("readystatechange",drop);
      var c=card();if(c&&c.parentNode&&!html.classList.contains("acs-landing"))c.parentNode.removeChild(c);
    });
    return;
  }
  html.classList.add("acs-landing");
  // The landing's picture before the studio's modules and three.js, which share the same
  // slow link. Asked for here only: no one downloads a picture he is not shown (the
  // pictures in index.html load lazily, so a hidden landing fetches nothing).
  try{
    var picture=document.createElement("link");
    picture.rel="preload";picture.as="image";picture.type="image/webp";picture.href="/showcase/villa-aerial-640.webp";
    picture.setAttribute("imagesrcset","/showcase/villa-aerial-640.webp 640w, /showcase/villa-aerial-1080.webp 1080w");
    picture.setAttribute("imagesizes","(max-width: 820px) and (orientation: landscape) and (max-height: 520px) 40vw, (max-width: 820px) 100vw, 380px");
    picture.setAttribute("fetchpriority","high");
    document.head.appendChild(picture);
  }catch(e){}
  // Back from the page a link opened: the copy it took stays for Forward, and follows what he changes here.
  var along=!!kept&&copied()===kept.text.trim();
  if(brought){   // in the box as soon as it is drawn, before he can write in it again
    var fill=new MutationObserver(function(){
      var b=document.getElementById("guestIntroBrief");if(!b)return;
      fill.disconnect();if(!b.value){b.value=brought;keep(brought);}
    });
    fill.observe(html,{childList:true,subtree:true});
  }
  document.addEventListener("input",function(e){
    if(!e.target||e.target.id!=="guestIntroBrief")return;
    keep(e.target.value);
    if(along){if(written())carry(written());else uncarry();}
  });
  function card(){return document.getElementById("guestIntro");}
  // His words stay with this page of the tab, as the description's own box keeps its text
  // (ui/brief-decisions.mjs), until the studio has them; with what he pressed, if he did.
  function keep(text,action){
    try{
      var now=history.state,next={};
      if(!text&&!(now&&now.acsFirst))return;
      for(var k in now)if(k!=="acsFirst")next[k]=now[k];
      if(text)next.acsFirst={text:text,action:action||"",at:Date.now()};
      history.replaceState(next,"");
    }catch(e){}
  }
  // ``old``: kept before the studio, or a project, last took this tab's words. Those were these, taken along
  // by a link, or newer ones: Back on this page must not add them to what he has made since.
  function keptHere(){
    try{var it=history.state.acsFirst;return it.text.trim()?{text:it.text,action:it.action,old:!(it.at>usedAt())}:null;}catch(e){return null;}
  }
  function usedAt(){try{return Number(sessionStorage.getItem(USED_KEY))||0;}catch(e){return 0;}}
  // The studio has his words (ui/guest-brief-transfer.mjs says the same when a page takes the carried copy).
  function used(){try{sessionStorage.setItem(USED_KEY,String(Date.now()));}catch(e){}keep("");}
  function copied(){try{return sessionStorage.getItem(CARRY_KEY);}catch(e){return null;}}
  // Words a link took along come back with «الرئيسية» (the rules of ui/guest-brief-transfer.mjs takeGuestBrief,
  // for this page: the same tab, straight from the page they left, within a quarter of an hour).
  function takeCarried(){
    try{
      var text=sessionStorage.getItem(CARRY_KEY),from=JSON.parse(sessionStorage.getItem(CARRY_ORIGIN)),age=Date.now()-from.at,nav=window.navigation;
      if(!text||from.owner||from.google||window.opener||!(age>=0&&age<15*60*1000))return "";
      if(from.entry&&nav){
        var way=nav.entries().slice(0,nav.currentEntry.index+1),at=way.map(function(x){return x.key;}).indexOf(from.entry);
        if(at<0||way.slice(at+1).some(function(x){
          var u=new URL(x.url);
          return u.searchParams.get("signin")!=="1"&&["/","/terms","/privacy","/pricing","/help","/install/"].indexOf(u.pathname.replace(/\.html$/,""))<0;
        }))return "";
      }
      uncarry();
      return from.at>usedAt()?text:"";
    }catch(e){return "";}
  }
  // A link to another page (published, «/pricing.html» is «/pricing»), with his words not in the studio yet: they go along. The account's card must
  // have them, or he stays and is told; a page he only reads opens either way, and Back has them.
  function onLink(e){
    var a=e.target&&e.target.closest?e.target.closest("a[href]"):null,c=card(),inside=!!(a&&c&&c.contains(a));
    if(!a||e.defaultPrevented||e.button>0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||(a.target&&a.target!=="_self")
      ||!/^\/(?:$|[?#]|[\w-]+(?:\.html)?(?:$|[?#])|install\/)/.test(a.getAttribute("href")))return;
    var text=inside?written():state.old?"":state.words;
    if(text){
      keep(text,inside?"":(keptHere()||{}).action||"close");
      if(!carry(text)&&inside&&/[?&]signin=1/.test(a.getAttribute("href"))){
        e.preventDefault();say("تعذّر نقل وصفك. انسخه أولًا ثم افتح الدخول من تبويب جديد.");return;
      }
    }
    if(a.id==="guestIntroStart")leave();
  }
  // His words, kept for the next page of this tab as carryGuestBrief keeps them once the studio is open.
  function carry(text){
    try{
      var entry=window.navigation&&window.navigation.currentEntry;
      uncarry();
      sessionStorage.setItem(CARRY_ORIGIN,JSON.stringify({at:Date.now(),entry:entry?entry.key:undefined,open:hasKey(SESSION_KEY)}));
      sessionStorage.setItem(CARRY_KEY,text);
      return true;
    }catch(e){
      try{uncarry();}catch(x){}
      return false;
    }
  }
  function uncarry(){sessionStorage.removeItem(CARRY_KEY);sessionStorage.removeItem(CARRY_ORIGIN);}
  function say(text){var p=document.getElementById("guestIntroSaid");if(p){p.textContent=text;p.hidden=!text;}}
  function written(){var b=document.getElementById("guestIntroBrief");return b&&b.value?b.value.trim():"";}
  function dismiss(action){
    var c=card();
    state.pending=action;state.words=written();leave();keep(state.words,action);
    if(c&&c.parentNode)c.parentNode.removeChild(c);
    html.classList.remove("acs-landing");
    detach();
    if(state.left)state.left(action);   // the page without 3D is already under the card (engine-guard.js)
  }
  function swap(c,button){
    var gallery=c.querySelector(".guest-intro-gallery");if(!gallery)return;
    var plan=gallery.getAttribute("data-main")!=="plan";
    gallery.setAttribute("data-main",plan?"plan":"picture");
    button.textContent=plan?"الصورة":"المخطط";
    button.setAttribute("aria-label",plan?"عرض الصورة بدل المخطط":"عرض المخطط بدل الصورة");
  }
  function onClick(e){
    var c=card(),t=e.target&&e.target.closest?e.target.closest("a,button"):null;
    if(!c||!t||!c.contains(t))return;
    if(t.id==="guestIntroClose")dismiss("close");
    else if(t.id==="guestIntroTry")dismiss("try");
    else if(t.id==="guestIntroSample")dismiss("sample");
    else if(t.id==="guestIntroSwap")swap(c,t);
  }
  // Touching anything outside the card means the visitor has begun, as in the studio.
  function onPointer(e){var c=card();if(c&&!c.contains(e.target))dismiss("close");}
  function onKey(e){var c=card();if(c&&e.key==="Escape"&&c.contains(e.target))dismiss("close");}
  function detach(){
    document.removeEventListener("click",onClick);
    document.removeEventListener("pointerdown",onPointer,true);
    document.removeEventListener("keydown",onKey);
  }
  document.addEventListener("click",onClick);
  document.addEventListener("pointerdown",onPointer,true);
  document.addEventListener("keydown",onKey);
  state.adopt=detach;
})();
