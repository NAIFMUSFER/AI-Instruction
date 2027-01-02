/* ============================================================
   public/app/boot/engine-guard.js — production auth + ACS boot guard.
   Supabase credentials flow only through the pinned ACS backend. Local name-only
   entry is retained on localhost solely for deterministic development tests.
   ============================================================ */
(function(){
  "use strict";
  var SESSION_KEY="acs_supabase_session_v1", PROJECT_KEY="acs_project_v1", RECOVERY_KEY="acs_password_recovery_v1";
  var GOOGLE_KEY="acs_google_pkce_v1", GOOGLE_MAX_AGE=10*60*1000, googleNavigation=false;
  // The account a link opened (its id), until the workspace has said so (connected-workspace.mjs).
  var LINK_KEY="acs_link_account";
  var memorySession=null, refreshFlight=null, sessionEpoch=0, busy=false, mode="signin", emailExpanded=false;
  var onEntry=null, restoredSession=null, recoveryUserId=null, linkAccount=null;
  var callbackHash=typeof location.hash==="string"?new URLSearchParams(location.hash.slice(1)):null;
  var callbackQuery=new URLSearchParams(location.search||""), googleCallback=null;
  if(callbackQuery.has("code")||callbackQuery.has("error")){
    googleCallback={code:callbackQuery.get("code"),failed:callbackQuery.has("error")||callbackQuery.getAll("code").length!==1};
    ["code","error","error_code","error_description"].forEach(function(k){callbackQuery.delete(k);});
    var cleanQuery=callbackQuery.toString();
    history.replaceState(null,"",location.pathname+(cleanQuery?"?"+cleanQuery:"")+location.hash);
  }
  // Remove credential-bearing fragments before any asynchronous operation.
  if(callbackHash&&(callbackHash.has("refresh_token")||callbackHash.has("access_token")||callbackHash.has("error"))){
    history.replaceState(null,"",location.pathname+location.search);
  }else callbackHash=null;
  function byId(id){return document.getElementById(id);}
  function localHost(){return ["127.0.0.1","localhost","::1","[::1]"].indexOf(location.hostname)>=0;}
  function officialEntry(){
    // Account services accept only the official site's origin (backend CORS).
    // A Netlify preview or branch copy sends sign-in to that site instead of
    // calling the backend and reporting a misleading network failure. Only
    // harmless parameters travel: never a code, error, token or fragment.
    var a=window.ACS_API, site=a&&typeof a.officialOrigin==="string"?a.officialOrigin.replace(/\/+$/,""):"";
    var official=a&&Array.isArray(a.officialOrigins)?a.officialOrigins:[site];
    if(!site||localHost()||official.indexOf(location.origin)>=0)return "";
    try{
      var target=new URL(site), from=new URLSearchParams(location.search||""), keep=new URLSearchParams();
      if(target.protocol!=="https:"||target.origin!==site)return "";
      keep.set("signin","1");
      ["example","debug"].forEach(function(k){from.getAll(k).forEach(function(v){keep.append(k,v);});});
      target.pathname=location.pathname||"/";target.search=keep.toString();
      return target.origin===site?target.href:"";
    }catch(e){return "";}
  }
  var officialSignin=officialEntry();
  function hasStoredKey(key){
    // Decide entry using key names only; an explicit guest never reads account credentials.
    try{for(var i=0;i<localStorage.length;i++)if(localStorage.key(i)===key)return true;}catch(e){}
    return false;
  }
  var entryQuery=new URLSearchParams(location.search||"");
  // Owner 2026-12-02 «أدوات المجسّم»: a signed-in customer gets the visitor's model
  // tools on his own design. The signed-in workspace hands one approved version's
  // model to this tab only (sessionStorage) and opens «/?studio=1». This page then
  // runs the visitor's studio on that model: it reads no credential, calls no
  // server and saves nothing on this device. Without that hand-over, or once this
  // device is signed out, the address is the ordinary entry.
  var STUDIO_KEY="acs_member_studio_v1", memberStudio=null;
  if(entryQuery.get("studio")==="1"){
    try{
      var held=JSON.parse(sessionStorage.getItem(STUDIO_KEY)||"null");
      if(held&&held.v===1&&hasStoredKey(SESSION_KEY)&&typeof held.project_id==="string"&&held.project_id
        &&typeof held.revision_id==="string"&&held.revision_id&&Number.isSafeInteger(held.version)&&held.version>0
        &&typeof sessionStorage.getItem(STUDIO_KEY+":model")==="string")
        memberStudio={project_id:held.project_id,project_name:String(held.project_name||"").trim().slice(0,200),
          revision_id:held.revision_id,version:held.version,model_key:STUDIO_KEY+":model",notes_key:STUDIO_KEY+":notes"};
    }catch(e){memberStudio=null;}
    if(!memberStudio){
      try{sessionStorage.removeItem(STUDIO_KEY);sessionStorage.removeItem(STUDIO_KEY+":model");sessionStorage.removeItem(STUDIO_KEY+":notes");}catch(e){}
      entryQuery.delete("studio");
      var plainQuery=entryQuery.toString();
      history.replaceState(null,"",location.pathname+(plainQuery?"?"+plainQuery:"")+location.hash);
    }
  }
  var apartmentExample=!memberStudio&&entryQuery.getAll("example").length===1 && entryQuery.get("example")==="apartment-20x25";
  var guestEntry=!!memberStudio||entryQuery.get("guest")==="1"
    ||(!googleCallback&&!callbackHash&&entryQuery.get("signin")!=="1"
      &&!localHost()&&!hasStoredKey(SESSION_KEY)&&!hasStoredKey(RECOVERY_KEY));
  // FM-5: boot/landing.js (in <head>) told a visitor's page apart by the same rule, so that
  // no sign-in card is drawn for a visitor. This is the decision: a wrong guess is put right
  // here, and a customer's page drops the visitor's landing written in index.html.
  try{
    var root=document.documentElement;
    if(guestEntry)root.classList.add("acs-guest-boot");
    else{root.classList.remove("acs-guest-boot","acs-landing");var landing=document.getElementById("guestIntro");if(landing)landing.remove();}
  }catch(e){}
  // «saved=v1» is the link «مشاريعي على هذا الجهاز» gives to what this browser saved
  // before the launch. Nothing else opens it.
  var savedBeforeLaunch=!memberStudio&&entryQuery.get("guest")==="1"&&entryQuery.get("saved")==="v1";
  var guestProjectId=null;
  if(!memberStudio && guestEntry && entryQuery.get("guest")==="1" && !apartmentExample){
    if(entryQuery.get("new")==="1"){
      guestProjectId=crypto.randomUUID();
      history.replaceState(null,"",location.pathname+"?guest=1&project="+guestProjectId);
    }else if(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(entryQuery.get("project"))){
      guestProjectId=entryQuery.get("project");
    }
  }
  function api(path){
    // Auth always uses the configured origin. A model-server override must not
    // redirect passwords or refresh credentials to a different origin.
    var a=window.ACS_API;
    return a && typeof a.configured==="string" ? a.configured.replace(/\/+$/,"")+path : "";
  }
  function error(message,code,status){var e=new Error(message);e.code=code;e.status=status||0;return e;}
  function setStatus(text,bad,unavailable,retryGoogle){
    placeEmailHelp(false);
    var status=byId("acsAuthStatus"),login=byId("login"),googleLabel=byId("acsAuthGoogleLabel");
    if(status){
      if(!bad&&status.classList.contains("bad"))markInvalid(null);
      status.setAttribute("role",bad?"alert":"status");
      status.setAttribute("aria-live",bad?"assertive":"polite");
      status.textContent=text||"";
      status.classList.toggle("bad",!!bad);
    }
    if(login)login.classList.toggle("auth-outage",!!unavailable);
    if(googleLabel)googleLabel.textContent=retryGoogle?"إعادة المحاولة باستخدام Google":"المتابعة باستخدام Google";
  }
  // Final UI/UX audit FU-17: a field the message is about is marked invalid and takes the focus;
  // every other field is marked valid again. The message itself stays in #acsAuthStatus.
  var AUTH_FIELDS=["lgName","lgEmail","lgPassword","lgPasswordConfirm","lgProject"];
  function markInvalid(id){
    AUTH_FIELDS.forEach(function(f){var e=byId(f);if(e)e.setAttribute("aria-invalid",String(f===id));});
    // Keep the one, already-described message with its input when a phone
    // keyboard covers the top of the form. Service notices use the header.
    var bad=id&&byId(id),status=byId("acsAuthStatus");
    var target=bad?bad.closest&&bad.closest("#acsAuthEmailField,#acsAuthPasswordField,#acsAuthProjectField,#acsAuthConfirmField"):byId("acsAuthMessages");
    if(status&&target&&status.parentElement!==target)target.appendChild(status);
    if(bad&&bad.focus)bad.focus();
  }
  function showAuthError(failure,fallback,retryGoogle){
    var unavailable=failure.code==="AUTH_UPSTREAM_UNAVAILABLE"||failure.code==="AUTH_NETWORK"||failure.code==="AUTH_NOT_CONFIGURED";
    var message=unavailable?"خدمة الحسابات غير متاحة مؤقتًا. حاول مجددًا بعد قليل.":failure.message||fallback;
    if(unavailable&&retryGoogle)message="تعذّر الاتصال بخدمة الحسابات لإكمال الدخول باستخدام Google. أعد المحاولة بعد قليل.";
    if(failure.code==="AUTH_NETWORK")message=failure.blocked?failure.message:"تعذّر الاتصال بخدمة الحسابات. تحقّق من اتصالك ثم أعد المحاولة.";
    if(failure.code==="AUTH_EMAIL_UNAVAILABLE"||failure.code==="email_address_not_authorized")
      message="تعذّر إرسال رسالة الحساب. حاول لاحقًا أو استخدم «تواصل معنا» أسفل الصفحة.";
    if(failure.code==="over_email_send_rate_limit")
      message="بلغنا حدّ طلبات البريد. انتظر قليلًا قبل المحاولة مجددًا، واستخدم أحدث رابط إذا وصلتك عدة رسائل.";
    if(failure.code==="AUTH_UPSTREAM_INVALID_RESPONSE")
      message="تعذّر التحقق من نتيجة الطلب. حاول مجددًا بعد قليل.";
    setStatus(message,true,unavailable,retryGoogle);
    revealAuthStatus();
  }
  // A receipt is not proof of delivery or registration. Move the existing
  // actions next to it on phones, without duplicating buttons or sending mail.
  function placeEmailHelp(nearNotice){
    var resend=byId("acsAuthResend"),help=resend&&resend.parentElement;
    var target=byId(nearNotice?"acsAuthMessages":"acsAuthEmailBox");
    if(help&&target&&help.parentElement!==target)target.appendChild(help);
  }
  function emailNotice(message,bad,helpFirst){
    setStatus(message,bad);
    if(helpFirst&&mode==="signin")placeEmailHelp(true);
    var status=byId("acsAuthStatus");
    if(status){status.setAttribute("tabindex","-1");status.focus();}
    revealAuthStatus();
  }
  var INBOX_HINT="راجع الوارد والرسائل المزعجة («البريد غير الهام» في Outlook). استخدم أحدث رابط.";
  function emailSignin(message,bad){
    clearPassword();byId("lgPasswordConfirm").value="";
    emailExpanded=true;setMode("signin");
    emailNotice(message,bad,true);
  }
  function pendingSignup(){
    awaitedEmail=byId("lgEmail").value.trim().toLowerCase();
    emailSignin("إذا كان الحساب يحتاج تأكيدًا، انتظر الرسالة بضع دقائق. "+INBOX_HINT+" إذا سبق لك التسجيل، ادخل بطريقتك المعتادة عبر Google أو بكلمة المرور.",false);
  }
  function revealAuthStatus(){
    var status=byId("acsAuthStatus");
    if(status&&status.scrollIntoView)status.scrollIntoView({block:"nearest"});
  }
  function setBusy(value){
    busy=!!value;
    ["lgGo","lgSignup","acsAuthGoogle","acsAuthRecover","acsAuthResend"].forEach(function(id){var e=byId(id);if(e)e.disabled=busy;});
    var form=byId("acsAuthForm");if(form)form.setAttribute("aria-busy",String(busy));
  }
  // A visitor's description waits in this tab (ui/guest-brief-transfer.mjs, which owns these
  // rules and takes it once his project opens). The card only says so: how long it still holds,
  // in ms, 0 when it would not be taken. Nothing is used up here.
  var CARRY_KEY="acs_carry_brief", CARRY_ORIGIN="acs_carry_origin", CARRY_MS=15*60*1000;
  var googleTrip=0, keptTimer=0, awaitedEmail="";
  function carriedFor(){
    try{
      if(guestEntry||officialSignin||window.opener||!sessionStorage.getItem(CARRY_KEY))return 0;
      var from=JSON.parse(sessionStorage.getItem(CARRY_ORIGIN)), age=Date.now()-from.at;
      if(!Number.isSafeInteger(from.at)||age<0||age>=CARRY_MS)return 0;
      if(from.entry&&!(Number.isSafeInteger(from.google)&&from.google===googleTrip)){
        var nav=window.navigation, before=nav.entries().slice(0,nav.currentEntry.index);
        // From the page the words left, or the one that kept them (keepHere), straight to this one.
        if(!(from.here&&from.here===nav.currentEntry.key)&&![from.entry,from.here].some(function(key){
          var at=key?before.map(function(e){return e.key;}).indexOf(key):-1;
          return at>=0&&!before.slice(at+1).some(function(e){
            var u=new URL(e.url);
            return u.searchParams.get("signin")!=="1"&&["/","/terms","/privacy","/pricing","/help","/install/"].indexOf(u.pathname.replace(/\.html$/,""))<0;
          });
        }))return 0;
      }
      return CARRY_MS-age;
    }catch(e){return 0;}
  }
  function showKept(){
    var line=byId("acsAuthKept"),left=carriedFor();
    clearTimeout(keptTimer);
    if(!line)return;
    var owned=true;try{owned=!!JSON.parse(sessionStorage.getItem(CARRY_ORIGIN)).owner;}catch(e){}   // one account's: who reads this may be another
    line.hidden=!left||owned||["signin","signup","project","resume"].indexOf(mode)<0;
    if(line.hidden)return;
    line.textContent=awaitedEmail&&mode==="signin"?"وصفك محفوظ في هذا التبويب لدقائق. أبقه مفتوحًا، وعد إليه بعد تأكيد بريدك."
      :"وصفك محفوظ معك، وتجده في مشروعك بعد "+(mode==="signup"?"التسجيل":"الدخول")+".";
    keptTimer=setTimeout(showKept,left);
  }
  // Leaving for Google empties the tab's list of pages: the request he leaves with is written
  // beside the description, and its answer is what shows the same tab came back.
  function keepThroughGoogle(id){
    if(!carriedFor())return;
    try{
      var from=JSON.parse(sessionStorage.getItem(CARRY_ORIGIN));from.google=id;
      sessionStorage.setItem(CARRY_ORIGIN,JSON.stringify(from));
    }catch(e){}
  }
  // His projects did not open and this page will be opened again (workspaceMissing, below): the
  // answer from Google is good for one opening, so this very page shows the tab too. The words are his
  // from now on: no other account takes them, and he finds them after signing out and in again. (Where
  // an account was open before he wrote, it may be another person's: his project asks first, as always.)
  // Answers how long they still hold, in ms.
  function keepHere(){
    var left=carriedFor();
    try{
      if(!left)return 0;
      var from=JSON.parse(sessionStorage.getItem(CARRY_ORIGIN)),me=loadSession().user.id;
      if(from.owner&&from.owner!==me)return 0;
      if(from.entry)from.here=window.navigation.currentEntry.key;
      if(from.open===false)from.owner=me;
      sessionStorage.setItem(CARRY_ORIGIN,JSON.stringify(from));
      return left;
    }catch(e){return 0;}
  }
  function setMode(next){
    markInvalid(null);
    if(next!=="update")recoveryUserId=null;
    if(next!=="link")linkAccount=null;
    mode=next;
    var google=byId("acsAuthGoogleField");if(google)google.hidden=next!=="signin"&&next!=="signup";
    var local=localHost(), signup=next==="signup", project=next==="project", resume=next==="resume"||next==="link";
    var recover=next==="recover", confirm=next==="confirm", update=next==="update";
    // Email and password sit behind one button on the sign-in screen; every
    // other mode needs the form. Localhost opens it for the name-only dev entry.
    var emailOpen=next!=="signin"||emailExpanded||local;
    var login=byId("login");if(login)login.setAttribute("data-auth-mode",next);
    var box=byId("acsAuthEmailBox"),toggle=byId("acsAuthEmailToggle");
    if(box)box.hidden=!emailOpen;
    if(toggle){toggle.hidden=emailOpen;toggle.setAttribute("aria-expanded",String(emailOpen));}
    var name=byId("acsAuthNameField"), p=byId("acsAuthProjectField"), cred=byId("acsAuthCredentials");
    if(name)name.hidden=!local&&!signup;
    if(p)p.hidden=!local&&!project;
    if(cred)cred.hidden=project||resume;
    var ef=byId("acsAuthEmailField"),pf=byId("acsAuthPasswordField"),cf=byId("acsAuthConfirmField");
    if(ef)ef.hidden=update;if(pf)pf.hidden=recover||confirm;if(cf)cf.hidden=!update;
    var title=byId("acsAuthTitle");if(title)title.textContent=resume?"العودة إلى مشروعك":project?"أنشئ مشروعك الأول":signup?"حساب جديد":"تسجيل الدخول";
    var lead=byId("acsAuthLead");if(lead)lead.textContent=resume||project||recover||confirm||update?"":signup?"سجّل مجانًا لحفظ مشاريعك ومتابعتها من أي جهاز.":"تابع مشاريعك وافتح تصاميمك من أي جهاز.";
    var free=byId("acsAuthFree");if(free)free.hidden=!signup;   // what is free, and the terms, before an account is made
    var go=byId("lgGo");if(go)go.textContent=next==="link"?"المتابعة بحسابي":resume?"إعادة المحاولة":project?"فتح المشروع":signup?"إنشاء الحساب":"تسجيل الدخول";
    var back=byId("lgSignup");if(back)back.textContent=linkAccount?"الانتقال إلى حساب الرابط":project||resume?"استخدام حساب آخر":signup?"لديّ حساب — تسجيل الدخول":"إنشاء حساب جديد";
    var pw=byId("lgPassword");if(pw){pw.autocomplete=signup?"new-password":"current-password";pw.placeholder=signup?"8 أحرف على الأقل":"كلمة المرور";}
    // Screen readers should announce only the fields required for this step.
    // The development entry can open locally without credentials.
    var credentials=emailOpen&&!project&&!resume&&(!local||signup||update||confirm||recover);
    var email=byId("lgEmail"),repeat=byId("lgPasswordConfirm"),projectName=byId("lgProject");
    if(email)email.required=credentials&&!update;
    if(pw){pw.required=credentials&&!recover&&!confirm;pw.minLength=signup||update?8:0;}
    if(repeat){repeat.required=update;repeat.minLength=update?8:0;}
    if(projectName)projectName.required=project;
    if(recover||confirm||update){
      if(title)title.textContent=update?"اختر كلمة مرور جديدة":confirm?"تأكيد البريد الإلكتروني":"استعادة الحساب";
      if(go)go.textContent=update?"حفظ كلمة المرور":confirm?"إرسال رسالة التأكيد":"إرسال رابط الاستعادة";
      if(back)back.textContent="العودة إلى تسجيل الدخول";
      if(pw)pw.autocomplete="new-password";
      if(update&&pw)pw.placeholder="8 أحرف على الأقل";
    }
    ["acsAuthRecover","acsAuthResend"].forEach(function(id){var b=byId(id);if(b)b.hidden=next!=="signin";});
    showKept();
  }
  async function acsFetchJSON(path,body,token,timeoutMs){
    if(guestEntry)throw error("سجّل الدخول لاستخدام الذكاء والحفظ السحابي. التجربة الحالية محلية على جهازك.","GUEST_SIGNIN_REQUIRED",401);
    // The backend refuses this origin; fail here, without a request, and say where sign-in works.
    if(officialSignin)throw error("تسجيل الدخول متاح على الموقع الرسمي فقط.","AUTH_OFFICIAL_SITE_REQUIRED",421);
    // A workspace request is not a sign-in: name the service the member was using (audit FA-08).
    var signin=/^\/v1\/auth\//.test(String(path)), service=signin?"خدمة الدخول":"الخادم";
    var url=api(path);if(!url)throw error(signin?"تعذّر الاتصال بخدمة الدخول.":"تعذّر الاتصال بالخادم.","AUTH_NOT_CONFIGURED",503);
    var headers={"content-type":"application/json","accept":"application/json"};
    if(token)headers.authorization="Bearer "+token;
    var controller=new AbortController(), timer=setTimeout(function(){controller.abort();},Math.min(120000,Math.max(1000,Number(timeoutMs)||15000)));
    try{
      var res=await fetch(url,{method:"POST",headers:headers,body:JSON.stringify(body||{}),cache:"no-store",credentials:"omit",redirect:"error",signal:controller.signal});
      var data;try{data=JSON.parse(await res.text());}catch(e){throw error("استجابة "+service+" غير مكتملة. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);}
      if(!res.ok){
        var detail=data&&data.error;
        var failed=error(detail&&detail.message||"تعذّر إكمال العملية. حاول مجددًا.",detail&&detail.code||"AUTH_FAILED",res.status);
        if(!(detail&&detail.message))failed.unsaid=true;   // our own words: whoever asked can say what did not happen
        // The reference the server logged this refusal under (audit BE-03): the page
        // shows it, so a member can quote it and the operator can find the line.
        var rid=detail&&detail.request_id;
        if(typeof rid!=="string"||!rid){try{rid=res.headers.get("x-request-id");}catch(e){rid=null;}}
        if(typeof rid==="string"&&/^[A-Za-z0-9_-]{4,64}$/.test(rid))failed.requestId=rid;
        throw failed;
      }
      if(!data||typeof data!=="object"||Array.isArray(data))throw error("استجابة "+service+" غير صالحة. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);
      return data;
    }catch(e){
      if(e&&typeof e.code==="string"&&typeof e.status==="number")throw e;
      // Audit SEC-08: a request the browser could not send while the device says it is online
      // was stopped on the way (a work network's filter, a firewall) or the service is down;
      // «تحقق من الإنترنت» sent the member to a connection that works.
      var blocked=!!e&&e.name==="TypeError"&&!(typeof navigator==="object"&&navigator&&navigator.onLine===false);
      var lost=error(blocked?"تعذّر الوصول إلى "+service+": ربما حُجب الطلب في الطريق (مرشّح شبكة العمل أو جدار حماية) أو "+service+" غير متاح الآن. أعد المحاولة بعد قليل أو جرّب شبكة أخرى مثل بيانات الجوال؛ لم تُحذف جلستك."
        :"تعذّر الاتصال. تحقق من الإنترنت وحاول مجددًا؛ لم تُحذف جلستك.","AUTH_NETWORK",0);
      if(blocked)lost.blocked=true;
      throw lost;
    }finally{clearTimeout(timer);}
  }
  function loadSession(){
    if(guestEntry)return null;
    if(memorySession)return memorySession;
    try{var s=JSON.parse(localStorage.getItem(SESSION_KEY)||"null");
      if(isSession(s))return s;
    }catch(e){}return null;
  }
  function isSession(s){return !!s&&typeof s.access_token==="string"&&!!s.access_token&&typeof s.refresh_token==="string"&&!!s.refresh_token&&!!s.user&&typeof s.user.id==="string"&&!!s.user.id;}
  function saveSession(s){
    if(!isSession(s))return null;
    var old=loadSession();
    if(!old||old.user.id!==s.user.id)forgetProject();
    var expires=Number(s.expires_at||0);
    if(!expires&&Number(s.expires_in)>0)expires=Math.floor(Date.now()/1000)+Number(s.expires_in);
    var slim={access_token:s.access_token,refresh_token:s.refresh_token,expires_at:Number.isFinite(expires)?expires:0,
      user:{id:s.user.id,email:s.user.email||"",user_metadata:{name:s.user.user_metadata&&(s.user.user_metadata.name||s.user.user_metadata.full_name)||""}}};
    memorySession=slim;
    try{localStorage.setItem(SESSION_KEY,JSON.stringify(slim));}catch(e){}
    return slim;
  }
  var EXPIRED_MESSAGE="انتهت جلسة الدخول. سجّل الدخول مجددًا؛ مشروعك وتصاميمه المحفوظة كما هي.";
  function closePrivateProject(){
    restoredSession=null;
    if(window.ACS){delete window.ACS.authSession;delete window.ACS.project;window.ACS.projectId=null;}
    var workspace=byId("designWorkspace");
    if(workspace)workspace.hidden=true;
    // The workspace stops following and closes its windows (ui/connected-workspace.mjs): one left
    // open and modal behind the sign-in took every press of it.
    document.dispatchEvent(new CustomEvent("acs:session-over"));
    document.body.classList.remove("acs-connected","acs-entered");
    var login=byId("login");
    if(login){login.setAttribute("role","main");login.classList.remove("acs-hidden");}
  }
  function clearSession(){
    if(guestEntry)return;
    sessionEpoch++;memorySession=null;
    forgetGoogle();
    closePrivateProject();
    forgetProject();try{localStorage.removeItem(SESSION_KEY);localStorage.removeItem(RECOVERY_KEY);localStorage.removeItem("acs_user");}catch(e){}
    try{sessionStorage.removeItem(LINK_KEY);}catch(e){}
  }
  // minSeconds: how long the token must still last (at least a minute). A
  // workspace job runs with the token it starts with, so a start asks for one
  // that outlives the job (connected-workspace.mjs); Infinity renews in any case.
  async function freshSession(minSeconds){
    var s=loadSession();if(!s)return null;
    if(Number(s.expires_at)>Math.floor(Date.now()/1000)+Math.max(60,Number(minSeconds)||0))return s;
    if(refreshFlight)return refreshFlight;
    var epoch=sessionEpoch, token=s.refresh_token;
    refreshFlight=(async function(){
      try{
        var next=await acsFetchJSON("/v1/auth/refresh",{refresh_token:token});
        if(epoch!==sessionEpoch)return null;
        var current=loadSession();
        if(!current||current.refresh_token!==token)return current;
        var valid=saveSession(next);
        if(!valid)throw error("تعذّر تجديد الجلسة. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);
        return valid;
      }catch(e){
        if(epoch!==sessionEpoch)return null;
        if(e.status===400||e.status===401||e.status===403){
          // Another tab may already have rotated the token. Do not erase its session.
          var current=loadSession();
          if(current&&current.refresh_token!==token)return current;
          // Audit UXAD-08: an expiry while a project was open closed it onto a bare login card.
          var open=!!(window.ACS&&window.ACS.authSession);
          clearSession();
          if(open){setMode("signin");setStatus(EXPIRED_MESSAGE,false);}
          return null;
        }
        throw e;
      }finally{refreshFlight=null;}
    })();
    return refreshFlight;
  }
  // Live QA 2026-12-10: a refreshed tab reopened the project last opened in another tab. This
  // tab's project (sessionStorage) comes first; the last one opened anywhere opens a new tab.
  function tabProject(){try{return sessionStorage.getItem(PROJECT_KEY);}catch(e){return null;}}
  function keepProject(project){var text=JSON.stringify(project);try{localStorage.setItem(PROJECT_KEY,text);}catch(e){}try{sessionStorage.setItem(PROJECT_KEY,text);}catch(e){}}
  // What this tab keeps of a project goes with it: a design left running and an example to open
  // (ui/ready-examples.mjs), a project just deleted. They name the project of whoever signed in.
  function forgetTab(){[PROJECT_KEY,"acs_left_running","acs_open_example","acs_project_deleted"].forEach(function(key){try{sessionStorage.removeItem(key);}catch(e){}});}
  function forgetProject(){try{localStorage.removeItem(PROJECT_KEY);}catch(e){}forgetTab();}
  async function bootstrapProject(session,name){
    var body={name:String(name||"").trim()};
    if(!name){try{var remembered=JSON.parse(tabProject()||localStorage.getItem(PROJECT_KEY)||"null");if(remembered&&remembered.id)body.project_id=remembered.id;}catch(e){}}
    var out;
    try{out=await acsFetchJSON("/v1/auth/bootstrap-project",body,session.access_token);}
    catch(e){if(e.code!=="PROJECT_NOT_AVAILABLE")throw e;forgetProject();out=await acsFetchJSON("/v1/auth/bootstrap-project",{},session.access_token);}
    if(!out.project||typeof out.project.id!=="string"||!out.project.id)throw error("لم يتم فتح المشروع. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);
    keepProject(out.project);
    return out;
  }
  function values(){return {name:byId("lgName").value.trim(),email:byId("lgEmail").value.trim(),password:byId("lgPassword").value,project:byId("lgProject").value.trim()};}
  function clearPassword(){var pw=byId("lgPassword");if(pw){pw.value="";pw.type="password";}var t=byId("acsPasswordToggle");if(t){t.textContent="إظهار";t.setAttribute("aria-label","إظهار كلمة المرور");t.setAttribute("aria-pressed","false");}}
  function forgetGoogle(){try{sessionStorage.removeItem(GOOGLE_KEY);}catch(e){}}
  function pendingGoogle(){try{return JSON.parse(sessionStorage.getItem(GOOGLE_KEY)||"null");}catch(e){return null;}}
  function openOfficialSite(){
    // Nothing typed here travels: the password is cleared before navigating.
    clearPassword();forgetGoogle();
    setStatus("جارٍ فتح الموقع الرسمي لتسجيل الدخول…",false);
    location.assign(officialSignin);
  }
  function showOfficialSite(){
    // A copy the backend refuses uses no callback, stored session or Google proof.
    googleCallback=null;callbackHash=null;forgetGoogle();
    var link=byId("acsAuthOfficialLink"),notice=byId("acsAuthOfficial");
    if(link)link.setAttribute("href",officialSignin);
    if(notice)notice.hidden=false;
  }
  var googleAlias="https://sprightly-selkie-d906c3.netlify.app";
  async function startGoogle(){
    if(busy||(mode!=="signin"&&mode!=="signup"))return;
    if(officialSignin){openOfficialSite();return;}
    clearPassword();setBusy(true);setStatus("جارٍ فتح تسجيل الدخول باستخدام Google…",false);
    var epoch=++sessionEpoch;
    try{
      if(typeof crypto==="undefined"||!crypto.subtle)throw error("افتح الموقع في متصفح حديث لإكمال الدخول باستخدام Google.","GOOGLE_BROWSER_UNSUPPORTED");
      var bytes=crypto.getRandomValues(new Uint8Array(32));
      var verifier=Array.from(bytes,function(b){return b.toString(16).padStart(2,"0");}).join("");
      var digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(verifier));
      if(epoch!==sessionEpoch)return;
      var challenge=btoa(String.fromCharCode.apply(null,new Uint8Array(digest))).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
      // Fail before navigating if this browser cannot retain the proof in this tab.
      var current=loadSession(), pending={verifier:verifier,created_at:Date.now(),user_id:current?current.user.id:null};
      sessionStorage.setItem(GOOGLE_KEY,JSON.stringify(pending));
      if(!pendingGoogle())throw error("اسمح بتخزين بيانات الموقع ثم حاول مرة أخرى.","GOOGLE_STORAGE_UNAVAILABLE");
      var out=await acsFetchJSON("/v1/auth/google/start",{code_challenge:challenge});
      if(epoch!==sessionEpoch){forgetGoogle();return;}
      if(out.google_entry==="netlify"&&location.origin!==googleAlias&&
          Array.isArray(window.ACS_API.officialOrigins)&&window.ACS_API.officialOrigins.includes(googleAlias)){
        // Discard this proof. Start a new flow on the registered callback
        // origin. No form field, query, token or proof travels with the user.
        forgetGoogle();
        location.assign(googleAlias+"/?signin=1&start_google=1");googleNavigation=true;
        return;
      }
      var callback=new URL(out.redirect_to), dest=new URL(out.url);
      if(callback.protocol!=="https:"||callback.origin!==location.origin||callback.search||callback.hash||
         callback.username||callback.password||(out.redirect_to!==callback.href&&out.redirect_to!==callback.origin)){
        throw error("افتح الموقع الرسمي لـ ACS لإكمال الدخول باستخدام Google.","GOOGLE_CALLBACK_ORIGIN");
      }
      if(dest.protocol!=="https:"||dest.username||dest.password||dest.pathname!=="/auth/v1/authorize"||dest.hash||
        dest.searchParams.get("provider")!=="google"||dest.searchParams.get("code_challenge")!==challenge||
        dest.searchParams.get("code_challenge_method")!=="s256"||dest.searchParams.getAll("redirect_to").length!==1||
        dest.searchParams.get("redirect_to")!==out.redirect_to){
        throw error("تعذّر بدء الدخول باستخدام Google. حاول لاحقًا.","AUTH_INVALID_RESPONSE",502);
      }
      pending.redirect_to=callback.href;sessionStorage.setItem(GOOGLE_KEY,JSON.stringify(pending));
      keepThroughGoogle(pending.created_at);
      location.assign(dest.href);googleNavigation=true;
    }catch(e){
      forgetGoogle();showAuthError(typeof e.code==="string"?e:{},"تعذّر بدء الدخول باستخدام Google. اسمح بتخزين بيانات الموقع وحاول مجددًا.",true);
    }finally{if(!googleNavigation)setBusy(false);}
  }
  function acceptGoogleCallback(){
    var pending=pendingGoogle(), incoming=googleCallback;googleCallback=null;
    // Supabase may return an OAuth cancellation in the URL fragment.
    if(!incoming&&pending&&callbackHash&&callbackHash.has("error")){
      incoming={failed:true};callbackHash=null;
    }
    forgetGoogle();
    if(!incoming)return false;
    var current=loadSession(), age=pending&&Date.now()-Number(pending.created_at);
    if(pending&&age>=0&&age<=GOOGLE_MAX_AGE&&pending.redirect_to===location.origin+location.pathname)googleTrip=pending.created_at;
    callbackHash=null;clearPassword();setMode("signin");
    if(incoming.failed)return googleRefused("لم يكتمل الدخول باستخدام Google."," يمكنك المحاولة مرة أخرى.");
    if(!pending||!Number.isFinite(age)||age<0||age>GOOGLE_MAX_AGE||
      typeof pending.verifier!=="string"||!/^[a-f0-9]{64}$/.test(pending.verifier)||
      pending.redirect_to!==location.origin+location.pathname||pending.user_id!==(current?current.user.id:null)||
      typeof incoming.code!=="string"||!/^[a-f0-9-]{36}$/i.test(incoming.code)){
      return googleRefused("انتهت محاولة الدخول أو فُتحت في تبويب آخر."," أعد المحاولة باستخدام Google.");
    }
    setBusy(true);setStatus("جارٍ إكمال الدخول باستخدام Google…",false);
    var epoch=++sessionEpoch;
    return (async function(){try{
      var raw=await acsFetchJSON("/v1/auth/google/exchange",{auth_code:incoming.code,code_verifier:pending.verifier});
      if(epoch!==sessionEpoch)return true;
      var session=saveSession(raw);
      if(!session)throw error("لم تكتمل جلسة الدخول. حاول باستخدام Google من جديد.","AUTH_INVALID_RESPONSE",502);
      try{localStorage.removeItem(RECOVERY_KEY);}catch(e){}
      await finishSession(session,"");
    }catch(e){
      if(loadSession()&&(e.status===0||e.status>=500))setMode("resume");
      showAuthError(e,"تعذّر إكمال الدخول باستخدام Google. ابدأ المحاولة من جديد.",mode==="signin");
    }finally{setBusy(false);}
    return true;
    })();
  }
  function startRecovery(session,message){
    recoveryUserId=session.user.id;
    setMode("update");setStatus(message,false);byId("lgPassword").focus();
  }
  async function accountAction(v){
    if(mode==="update"){
      if(v.password.length<8||v.password!==byId("lgPasswordConfirm").value){setStatus("اكتب كلمة مرور من 8 أحرف على الأقل، واجعل حقل التأكيد مطابقًا لها.",true);markInvalid(v.password.length<8?"lgPassword":"lgPasswordConfirm");return;}
    }else if(!v.email||!byId("lgEmail").validity.valid){setStatus("أدخل البريد الإلكتروني الذي أنشأت به الحساب.",true);markInvalid("lgEmail");return;}
    markInvalid(null);
    setBusy(true);setStatus("جارٍ إكمال الطلب…",false);
    try{
      if(mode==="update"){
        var s=await freshSession();
        if(!s||s.user.id!==recoveryUserId)throw error("انتهت صلاحية الاستعادة. اطلب رابطًا جديدًا.","AUTH_REQUIRED",401);
        var updated=await acsFetchJSON("/v1/auth/update-password",{password:v.password},s.access_token);
        if(updated.ok!==true)throw error("تعذّر التحقق من تغيير كلمة المرور. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);
        // Explicitly return to sign-in; no project is opened during recovery.
        if(recoveryUserId!==s.user.id)return;
        byId("lgEmail").value=s.user.email||"";
        clearPassword();byId("lgPasswordConfirm").value="";clearSession();
        emailExpanded=true;setMode("signin");
        emailNotice("تم تغيير كلمة المرور. سجّل الدخول بكلمة المرور الجديدة.",false);
      }else{
        var out=await acsFetchJSON(mode==="confirm"?"/v1/auth/resend-confirmation":"/v1/auth/recover",{email:v.email});
        if(out.ok!==true)throw error("تعذّر التحقق من طلب الرسالة. حاول مجددًا.","AUTH_INVALID_RESPONSE",502);
        var hint=mode==="confirm"?"إذا كان الحساب يحتاج تأكيدًا، ابحث عن رسالة التأكيد.":"إذا كان البريد مرتبطًا بحساب، ابحث عن رابط الاستعادة.";
        emailNotice(hint+" "+INBOX_HINT+" قد يمنع حدّ الإرسال وصول الرسالة. حاول لاحقًا أو اختر «تواصل معنا».",false);
      }
    }catch(e){
      if(mode==="update"&&(e.status===401||e.code==="reauthentication_needed")){
        var current=loadSession();
        if(current&&current.user.id===recoveryUserId)clearSession();
        emailSignin("انتهت صلاحية الاستعادة. اختر «نسيت كلمة المرور؟» لطلب رابط جديد.",true);
      }else showAuthError(e,"تعذّر إكمال الطلب.");
    }finally{setBusy(false);}
  }
  async function finishSession(session,projectName,name){
    try{
      var boot=await bootstrapProject(session,projectName);
      if(!loadSession()||loadSession().user.id!==session.user.id)return;
      restoredSession=null;clearPassword();setStatus("",false);
      onEntry({mode:"supabase",name:name||session.user.user_metadata&&session.user.user_metadata.name||session.user.email||"عميل",session:session,project:boot.project,user:boot.user});
    }catch(e){
      if(e.code==="PROJECT_NAME_REQUIRED"){
        restoredSession=session;clearPassword();setMode("project");setStatus("تم تسجيل الدخول. سمّ مشروعك لتبدأ.",false);byId("lgProject").focus();return;
      }
      throw e;
    }
  }
  async function submit(){
    if(busy)return;
    if(officialSignin){openOfficialSite();return;}
    if(mode==="resume"){await restore();return;}
    if(mode==="link"){await openHeldAccount();return;}
    var v=values();
    if(mode==="recover"||mode==="confirm"||mode==="update"){await accountAction(v);return;}
    if(localHost()&&mode!=="signup"&&!v.email&&!v.password){onEntry({mode:"local",name:v.name||"عميل",project:{name:v.project||"Local test project"}});return;}
    if(mode==="project"){
      if(!v.project){setStatus("اكتب اسم مشروعك.",true);markInvalid("lgProject");return;}
      markInvalid(null);
      setBusy(true);setStatus("جارٍ فتح المشروع…",false);
      try{var current=await freshSession();if(!current){setMode("signin");throw error("انتهت الجلسة. سجّل الدخول مجددًا.","AUTH_REQUIRED",401);}await finishSession(current,v.project);}
      catch(e){showAuthError(e,"تعذّر إكمال الطلب.");}finally{setBusy(false);}return;
    }
    if(!v.email||!byId("lgEmail").validity.valid){setStatus("أدخل بريدًا إلكترونيًا صحيحًا.",true);markInvalid("lgEmail");return;}
    if(!v.password){setStatus("أدخل كلمة المرور.",true);markInvalid("lgPassword");return;}
    if(mode==="signup"&&v.password.length<8){setStatus("كلمة المرور يجب أن تكون 8 أحرف على الأقل.",true);markInvalid("lgPassword");return;}
    markInvalid(null);
    setBusy(true);setStatus(mode==="signup"?"جارٍ إنشاء الحساب…":"جارٍ تسجيل الدخول…",false);
    var epoch=++sessionEpoch;
    try{
      var raw=await acsFetchJSON(mode==="signup"?"/v1/auth/signup":"/v1/auth/signin",{email:v.email,password:v.password,name:v.name});
      if(epoch!==sessionEpoch)return;
      var session=saveSession(raw);
      if(!session){
        var pending=raw.ok===true&&raw.pending_confirmation===true;
        var legacy=raw.user&&typeof raw.user.id==="string"&&raw.user.id.trim();
        if(mode!=="signup"||(!pending&&!legacy)||raw.ok===false||raw.error||raw.session!==null||"access_token" in raw||"refresh_token" in raw)
          throw error("لم تُرجع خدمة الدخول جلسة صالحة.","AUTH_INVALID_RESPONSE",502);
        pendingSignup();return;
      }
      clearPassword();await finishSession(session,v.project,v.name);
    }catch(e){
      if(loadSession()&&(e.status===0||e.status>=500))setMode("resume");
      if(mode==="signup"&&["user_already_exists","user_repeated_signup","email_exists"].includes(e.code))pendingSignup();
      else if(e.code==="email_not_confirmed")emailSignin("أكّد بريدك قبل تسجيل الدخول. "+INBOX_HINT+" يمكنك طلب رسالة تأكيد جديدة.",true);
      else if(e.code==="invalid_credentials")emailNotice("تحقّق من البريد وكلمة المرور، أو اختر «نسيت كلمة المرور؟». إذا سجلت عبر Google، استخدم زر Google.",true,true);
      else showAuthError(e,"تعذّر تسجيل الدخول.");
    }finally{setBusy(false);}
  }
  async function acceptEmailCallback(){
    var googleResult=acceptGoogleCallback();if(googleResult){await googleResult;return;}
    var incoming=callbackHash;callbackHash=null;
    if(!incoming){await openHeldAccount();return;}
    clearPassword();
    if(incoming.has("error")||!incoming.get("refresh_token")||incoming.getAll("refresh_token").length!==1){
      linkRefused("رابط التأكيد أو الاستعادة غير صالح أو منتهي.");return;
    }
    setBusy(true);setStatus("جارٍ التحقق من الرابط…",false);
    var epoch=++sessionEpoch, raw;
    try{
      raw=await acsFetchJSON("/v1/auth/refresh",{refresh_token:incoming.get("refresh_token")});
      if(epoch!==sessionEpoch)return;
      if(!isSession(raw))throw error("تعذّر التحقق من الرابط.","AUTH_INVALID_RESPONSE",502);
    }catch(e){
      if(e.status===400||e.status===401||e.status===403)linkRefused("تعذّر التحقق من الرابط.");
      else linkUnfinished(e);
      return;
    }finally{setBusy(false);}
    var held=loadSession();
    if(!held||held.user.id===raw.user.id){await openLinkAccount(raw,incoming.get("type"));return;}
    linkAccount={session:raw,type:incoming.get("type")};setMode("link");
    emailNotice("هذا الرابط يفتح حسابًا آخر: "+emailOf(raw)+". أنت داخل الآن بحساب "+emailOf(held)+
      ". إن انتقلت، فما تكتبه وترفعه بعدها يُحفظ في حساب الرابط لا في حسابك.",false);
  }
  // Audit 25 Dec 2026: a link signed the member out before it was checked, or moved him
  // into the account of whoever sent it, without a word. The account this browser holds
  // now stays until the member himself leaves it, and the one a link opens is named.
  function emailOf(s){return "\u2068"+(s.user.email||"بلا بريد")+"\u2069";}
  function linkRefused(why){
    var held=loadSession();
    if(!held){emailSignin(why+" استخدم أحدث رابط أو اطلب رسالة جديدة.",true);return;}
    setMode("link");emailNotice(why+" لم يتغير شيء: أنت داخل بحساب "+emailOf(held)+".",true);
  }
  function googleRefused(why,next){
    if(loadSession())linkRefused(why);
    else setStatus(why+next,true,false,true);
    return true;
  }
  function linkUnfinished(e){
    if(loadSession())setMode("resume");
    showAuthError(e,"تعذّر إكمال الطلب.");
  }
  async function openLinkAccount(raw,type){
    var held=loadSession();
    if(held&&held.user.id!==raw.user.id)clearSession();
    try{localStorage.removeItem(RECOVERY_KEY);}catch(e){}
    var s=saveSession(raw);
    if(type==="recovery"){
      try{localStorage.setItem(RECOVERY_KEY,s.user.id);}catch(e){}
      startRecovery(s,"تم التحقق. اختر كلمة مرور جديدة لحساب "+emailOf(s)+".");return;
    }
    try{sessionStorage.setItem(LINK_KEY,s.user.id);}catch(e){}
    setBusy(true);setStatus("جارٍ فتح المشروع…",false);
    try{await finishSession(s,"");}catch(e){linkUnfinished(e);}finally{setBusy(false);}
  }
  async function openHeldAccount(){
    var current=loadSession();
    try{if(current&&localStorage.getItem(RECOVERY_KEY)===current.user.id){startRecovery(current,"أكمل تغيير كلمة المرور، أو ارجع إلى تسجيل الدخول.");return;}}catch(e){}
    await restore();
  }
  async function restore(){
    // «ابدأ مجانًا» opens the new-account card (final UI/UX audit FU-03); every other way in opens sign-in.
    if(!loadSession()){setMode(entryQuery.get("signup")==="1"?"signup":"signin");return false;}
    setBusy(true);setStatus("جارٍ استعادة جلستك…",false);
    try{
      var session=await freshSession();
      if(!session){setMode("signin");setStatus("انتهت الجلسة. سجّل الدخول مجددًا.",false);return false;}
      await finishSession(session,"");return true;
    }catch(e){
      if(e.status===401||e.status===403){clearSession();setMode("signin");}
      else setMode("resume");
      showAuthError(e,"تعذّر فتح المشروع. حاول مجددًا.");return false;
    }finally{setBusy(false);}
  }
  function addLogout(){
    if(byId("acsLogout"))return;
    var header=document.querySelector("#left header");if(!header)return;
    var b=document.createElement("button");b.id="acsLogout";b.type="button";b.className="ghost";b.textContent="خروج";
    b.addEventListener("click",async function(){
      if(b.disabled)return;b.disabled=true;
      var s=loadSession();clearSession();
      // Audit UXAD-10/PDPL-07: signing out leaves none of this account's drafts, job
      // numbers or plan choices on a shared device (keys scoped acs_local_project:<id>:).
      try{var mark=s?"acs_local_project:"+s.user.id+":":null;for(var i=localStorage.length-1;mark&&i>=0;i--){var k=localStorage.key(i);if(k&&k.indexOf(mark)>=0)localStorage.removeItem(k);}}catch(e){}
      // Hide the current project immediately, even when the network is offline.
      document.body.classList.remove("acs-entered");
      byId("login").setAttribute("role","main");
      byId("login").classList.remove("acs-hidden");
      setStatus("جارٍ تسجيل الخروج…",false);
      try{if(s)await acsFetchJSON("/v1/auth/signout",{},s.access_token);}catch(e){}
      // Land on sign-in with a notice, not silently in the public demo.
      location.replace("/?signin=1&signed_out=1");
    });header.appendChild(b);
  }
  // The form is already on screen while the workspace modules delay
  // DOMContentLoaded. Opening the email fields is local. Keep submission
  // unavailable until the normal authentication handlers are installed.
  var emailToggle=byId("acsAuthEmailToggle");
  function openEmail(){
    if(busy)return;
    emailExpanded=true;
    setMode(mode);
    if(!onEntry){
      setBusy(true);
      if(waitedLong)stillLoading();else setStatus("جارٍ تجهيز تسجيل الدخول…",false);
    }
    byId("lgEmail").focus();
  }
  // Nothing on this card answers before the page's own files are in. One of them that hangs left him before
  // «جارٍ تجهيز تسجيل الدخول…» for good: he is told, and may try again. authInit takes the words away. Not one who
  // came by a mail link or from Google: it is held by this page alone, and opening it again would lose it.
  var waitedLong=false, ENTRY_SLOW_MS=15000;
  function stillLoading(){
    if(onEntry)return;
    waitedLong=true;
    var held=callbackHash||googleCallback,slow="الصفحة ما زالت تُحمّل، وقد يكون الاتصال بطيئًا. ";
    setStatus(slow+(held?"انتظر ولا تُعد تحميل الصفحة حتى نكمل طلبك.":"انتظر قليلًا أو أعد المحاولة."),false);
    if(held)return;
    var status=byId("acsAuthStatus"),again=document.createElement("button");
    again.type="button";again.id="acsAuthAgain";again.className="auth-text-button";again.textContent="إعادة المحاولة";
    again.addEventListener("click",function(){location.reload();});
    if(status)status.appendChild(again);
  }
  var slowTimer=guestEntry?0:setTimeout(stillLoading,ENTRY_SLOW_MS);
  if(emailToggle&&!guestEntry&&!officialSignin&&!callbackHash&&!googleCallback&&!hasStoredKey(SESSION_KEY))
    emailToggle.addEventListener("click",openEmail);
  showKept();
  function authInit(callback){
    onEntry=callback;
    clearTimeout(slowTimer);
    if(guestEntry){onEntry({mode:"guest",name:"ضيف · محلي"});return;}
    if(emailExpanded||waitedLong){setBusy(false);setStatus("",false);}
    setMode("signin");
    if(entryQuery.get("account_deleted")==="1"){
      setStatus("حُذف حسابك وكل مشاريعه وملفاتها نهائيًا.",false);
      history.replaceState(null,"",location.pathname+"?signin=1");
    }
    if(entryQuery.get("signed_out")==="1"){
      setStatus("تم تسجيل الخروج. يمكنك الدخول مرة أخرى، أو المتابعة بدون حساب.",false);
      history.replaceState(null,"",location.pathname+"?signin=1");
    }
    var guestLink=byId("acsAuthGuestLink");
    if(guestLink&&apartmentExample)guestLink.setAttribute("href","/?guest=1&example=apartment-20x25");
    var form=byId("acsAuthForm");
    if(form)form.addEventListener("submit",function(e){e.preventDefault();submit();});
    else byId("lgGo").addEventListener("click",submit);
    var google=byId("acsAuthGoogle");if(google)google.addEventListener("click",startGoogle);
    emailToggle=byId("acsAuthEmailToggle");if(emailToggle)emailToggle.addEventListener("click",openEmail);
    window.addEventListener("pageshow",function(e){
      if(e.persisted&&googleNavigation){googleNavigation=false;forgetGoogle();setBusy(false);setStatus("يمكنك المحاولة باستخدام Google مرة أخرى.",false);}
      if(e.persisted&&officialSignin)setStatus("",false);
    });
    byId("lgSignup").addEventListener("click",function(){
      if(busy)return;
      if(linkAccount){var chosen=linkAccount;linkAccount=null;openLinkAccount(chosen.session,chosen.type);return;}
      if(mode==="project"||mode==="resume"||mode==="link"||mode==="update")clearSession();
      clearPassword();byId("lgPasswordConfirm").value="";
      setStatus("",false);setMode(mode==="signin"?"signup":"signin");
      byId("acsAuthTitle").focus();
    });
    [["acsAuthRecover","recover"],["acsAuthResend","confirm"]].forEach(function(pair){
      var b=byId(pair[0]);if(b)b.addEventListener("click",function(){
        if(busy)return;
        clearPassword();setMode(pair[1]);setStatus("استخدم البريد نفسه الذي أنشأت به حسابك.",false);
        var email=byId("lgEmail");
        (email.value.trim()&&email.validity.valid?byId("lgGo"):email).focus();
      });
    });
    // Remove only a stale validation notice for the field being corrected.
    // Connectivity, service and account messages remain available.
    AUTH_FIELDS.forEach(function(id){
      var field=byId(id);
      if(field)field.addEventListener("input",function(){
        if(!busy&&field.getAttribute("aria-invalid")==="true")setStatus("",false);
      });
    });
    var toggle=byId("acsPasswordToggle");if(toggle)toggle.addEventListener("click",function(){var pw=byId("lgPassword"),show=pw.type==="password";pw.type=show?"text":"password";toggle.textContent=show?"إخفاء":"إظهار";toggle.setAttribute("aria-label",show?"إخفاء كلمة المرور":"إظهار كلمة المرور");toggle.setAttribute("aria-pressed",String(show));});
    window.addEventListener("storage",function(e){
      if(e.key!==SESSION_KEY && e.key!==null)return;
      sessionEpoch++;memorySession=null;
      var next=loadSession(),active=window.ACS&&window.ACS.authSession;
      if(mode==="update"&&(!next||next.user.id!==recoveryUserId)){
        emailSignin("تغيّرت جلسة الحساب في تبويب آخر. سجّل الدخول مجددًا أو اطلب رابط استعادة جديدًا.",true);
      }
      if(active&&(!next||next.user.id!==active.user.id)){
        closePrivateProject();forgetTab();
        location.reload();
      }
      // The confirmation link opened a tab of its own, which has no description. This tab, still
      // waiting for that same address, opens the project with it.
      if(!active&&!busy&&next&&awaitedEmail&&String(next.user.email).toLowerCase()===awaitedEmail&&carriedFor())restore();
    });
    if(officialSignin)showOfficialSite();
    else if(location.origin===googleAlias&&location.search==="?signin=1&start_google=1"&&
            !location.hash&&!googleCallback&&!callbackHash&&!hasStoredKey(SESSION_KEY)&&
            !hasStoredKey(RECOVERY_KEY)&&!pendingGoogle()){
      history.replaceState(null,"","/?signin=1");
      return startGoogle();
    }
    else acceptEmailCallback();
  }
  function storageScope(){
    // The member's model tools keep nothing on this device: no scope, so no local record.
    if(memberStudio)return null;
    if(guestEntry){
      if(guestProjectId)return "acs_guest_draft_"+guestProjectId;
      // «v2» is the launch: what a browser saved under «v1» was drawn by the versions before
      // it (the engine's demo, a list of rooms as a row of boxes) and opened first, as the
      // visitor's project, on the owner's phone, 2026-12-05. It is kept as it is, and the
      // visitor opens it from the list of this device's projects.
      var saved=savedBeforeLaunch?"v1":"v2";
      if(apartmentExample&&entryQuery.get("guest")==="1")return "acs_guest_apartment_20x25_"+saved;
      return "acs_guest_project_"+saved;
    }
    var a=window.ACS, uid=a&&a.authSession&&a.authSession.user&&a.authSession.user.id, pid=a&&a.projectId;
    if(localHost()){
      // The local editor works without a session. A signed-in local preview must
      // never share that editor's draft or use a previous account's storage.
      if(!a||!a.authSession)return "acs_local_project";
      var current=loadSession();
      if(!current||current.user.id!==uid)return null;
    }
    return typeof uid==="string"&&uid&&typeof pid==="string"&&pid ? "acs_local_project:"+uid+":"+pid : null;
  }
  window.ACS_AUTH={contract:"acs-production-auth/1.2",init:authInit,loadSession:loadSession,freshSession:freshSession,storageScope:storageScope,acsFetchJSON:acsFetchJSON,
    bootstrapProject:bootstrapProject,addLogout:addLogout,clearSession:clearSession,isLocalTestHost:localHost,isGuest:function(){return guestEntry;},googleTrip:function(){return googleTrip;},keepHere:keepHere,guestProjectId:guestProjectId,savedBeforeLaunch:savedBeforeLaunch,memberStudio:memberStudio};
})();

window.ACS = { ready:false, pending:null, guest:!!(window.ACS_AUTH&&window.ACS_AUTH.isGuest()),
  memberStudio:(window.ACS_AUTH&&window.ACS_AUTH.memberStudio)||null };
(function(){
  function byId(i){return document.getElementById(i);}
  // This classic fallback survives a failed ESM/WebGL graph. It is an explicit
  // read-only schematic, never a substitute for a user's saved project or 3D.
  /* BEGIN GENERATED GUEST PLANS */
  var guestPlans = {"warehouse":{"revision":"plan_ea80f4b496ab4c7a86b1faa9ef40ee9a","hash":"9ebd2862038c49fae1f455cbc057bf75df58fe4c95a862906e2d193e3c7ecd9f","levels":[{"index":0,"template":"ground","elevation":0}],"rooms":{"ground":[{"rect":[0,0,14,16],"name":"التخزين","id":"storage"},{"rect":[14,0,6,16],"name":"الشحن","id":"dispatch"}]}}};
  /* END GENERATED GUEST PLANS */
  // Launch test 2026-12-02: on a phone the 3D studio takes about 3 s to open, and
  // the schematic below («…غير متاحة في هذا العرض البديل», «إعادة محاولة العرض»)
  // flashed for those seconds as though the 3D had failed. While the 3D is only
  // loading, the guest sees a short loading card; the schematic and its retry come
  // when the 3D has failed, or is still not open after GUEST_FALLBACK_DELAY_MS.
  var GUEST_FALLBACK_DELAY_MS=8000;
  // Slow is not broken (final audit FM, 2026-12-08): on a slow phone (CPU 4x, 1.6 Mbps) the
  // studio opens at about 18 s, and the 12 s watchdog said «تعذّر تشغيل العرض ثلاثي الأبعاد»
  // first. With no boot error, a 3D still loading at 12 s is said to be loading; it is said
  // to have failed only past GUEST_BOOT_GIVE_UP_MS (a WebGL error says so at once).
  var GUEST_BOOT_GIVE_UP_MS=45000;
  function guestGiveUp(){
    setTimeout(function(){if(!window.ACS.ready&&!window.ACS.guestWorkspaceReady&&!window.ACS.guestBootSaid&&window.ACS.guestBootFailure)window.ACS.guestBootFailure(true);},GUEST_BOOT_GIVE_UP_MS-12000);
  }
  // Where Apple's AR Quick Look opens a rel="ar" link (an iPhone or iPad, which says so
  // itself; an iPad asking for the desktop site reports a Mac with a touch screen). The
  // studio's own link (guest-workspace.js appleQuickLook) is decided the same way.
  function appleQuickLook(){
    try{
      var ios=/iPad|iPhone|iPod/.test(navigator.userAgent||'')||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
      var probe=document.createElement('a');
      return ios&&!!(probe.relList&&probe.relList.supports&&probe.relList.supports('ar'));
    }catch(e){return false;}
  }
  // `lost`, below: the 3D's files did not all arrive (ui/local-studio-entry.mjs, or still on their way
  // when the page gives up), so the connection is named and not the browser.
  var LOST='والسبب غالبًا من الاتصال بالإنترنت. ',mainLost=false;
  // The page's own module never started, because one of the files it imports did not arrive.
  window.addEventListener('error',function(e){
    var at=e&&e.target;
    if(!at||at.tagName!=='SCRIPT'||at.type!=='module')return;
    mainLost=true;
    if(byId('acsGuestFallback')&&window.ACS.guestBootFailure)window.ACS.guestBootFailure(true);
  },true);
  // An error of the page's code. A file that did not arrive is recorded too (build-info.js, with no
  // message of its own), but it is asked for again, so alone it does not mean the 3D has failed.
  function codeFailed(){return (window.ACS_BOOT_ERRORS||[]).some(function(e){return !!e&&e.message!=='[object Event]';});}
  // What failed is said by whoever saw it fail. The 12 s and 45 s timers only guess, so once a
  // reason has been given they leave it as it is.
  function saysWhy(say){return function(lost){window.ACS.guestBootSaid=true;say(lost===true);};}
  function webglFailure(e){return /WebGL|creating.*context/i.test((e&&e.message)||'');}
  function guestFallback(){
    if(!window.ACS.guest||window.ACS.guestWorkspaceReady||byId('acsGuestFallback'))return;
    document.body.classList.add('acs-guest-fallback-active');
    if(window.ACS.memberStudio){
      // The member's model tools: while the studio loads, and if this browser cannot run it,
      // the way back to the project is on screen; no sample, no sign-in offer.
      var opening=document.createElement('section');opening.id='acsGuestFallback';
      opening.innerHTML='<div class="guest-fallback-card"><div><h1>أدوات المجسّم</h1><p id="acsGuestFallbackStatus" role="status">جارٍ فتح مجسّم مشروعك…</p><div class="guest-fallback-actions"><a id="memberFallbackBack" href="/">العودة إلى مشروعي</a><button type="button" id="guestFallbackReload">إعادة المحاولة</button></div></div></div>';
      document.body.appendChild(opening);
      byId('guestFallbackReload').onclick=function(){location.reload();};
      window.ACS.guestBootFailure=saysWhy(function(lost){var line=byId('acsGuestFallbackStatus');if(line){line.textContent=(lost?'لم تصل كل ملفات أدوات المجسّم، '+LOST+'أعد المحاولة، أو عد':'تعذّر تشغيل أدوات المجسّم في هذا المتصفح. عد')+' إلى مشروعك: مجسّم نسختك المعتمدة وملفاتها هناك كما هي.';line.setAttribute('role','alert');}});
      window.ACS.guestBootSlow=guestGiveUp;
      if(codeFailed())window.ACS.guestBootFailure();
      return;
    }
    var own=!!window.ACS_AUTH.guestProjectId;
    var loading=document.createElement('section');loading.id='acsGuestFallback';
    loading.setAttribute('data-engine-state','loading');loading.setAttribute('aria-busy','true');
    loading.innerHTML='<div class="guest-fallback-card guest-fallback-loading"><div><p class="guest-fallback-brand" lang="en">ACS</p><h1>'+(own?'مشروعك المحلي':'مثال ثلاثي الأبعاد')+'</h1>'
      +'<p id="acsGuestFallbackStatus" role="status">'+(own?'جارٍ فتح مساحة التصميم…':'جارٍ فتح المجسّم ثلاثي الأبعاد…')+'</p><span class="guest-fallback-spinner" aria-hidden="true"></span></div></div>';
    document.body.appendChild(loading);
    var timer=setTimeout(function(){guestSchematic(false);},GUEST_FALLBACK_DELAY_MS);
    window.ACS.guestBootFailure=saysWhy(function(lost){clearTimeout(timer);guestSchematic(true,lost);});
    window.ACS.guestBootSlow=function(){clearTimeout(timer);guestSchematic(false);guestGiveUp();};
    var own3d=own?codeFailed():(window.ACS_BOOT_ERRORS||[]).some(webglFailure);
    if(own3d||mainLost){window.ACS.guestBootFailure(!own3d);return;}
    window.addEventListener('error',function(e){if(webglFailure(e)&&byId('acsGuestFallback'))window.ACS.guestBootFailure();});
  }
  // The schematic (or, for a guest's own project, the retry card), in place of the
  // loading card: failed says the 3D could not run here, or (lost) that its files did not all arrive.
  function guestSchematic(failed,lost){
    var current=byId('acsGuestFallback');
    if(!window.ACS.guest||window.ACS.guestWorkspaceReady||!current)return;
    if(current.getAttribute('data-engine-state')!=='loading'){if(failed&&window.ACS.guestFallbackFailed)window.ACS.guestFallbackFailed(lost);return;}
    current.remove();
    if(window.ACS_AUTH.guestProjectId){
      var loading=document.createElement('section');loading.id='acsGuestFallback';loading.setAttribute('data-engine-state','waiting');
      loading.innerHTML='<div class="guest-fallback-card"><div><h1>مشروعك المحلي</h1><p id="acsGuestFallbackStatus" role="status">ما زالت مساحة التصميم تُفتح…</p><button type="button" id="guestFallbackReload">إعادة المحاولة</button></div></div>';
      document.body.appendChild(loading);
      byId('guestFallbackReload').onclick=function(){location.reload();};
      window.ACS.guestFallbackFailed=function(lost){var s=byId('acsGuestFallbackStatus');if(s){s.textContent=lost?'لم تصل كل ملفات الاستوديو، '+LOST+'أعد المحاولة.':'تعذّر تشغيل الاستوديو. جرّب متصفحًا يدعم العرض ثلاثي الأبعاد.';s.setAttribute('role','alert');}loading.setAttribute('data-engine-state','unavailable');};
      if(failed)window.ACS.guestFallbackFailed(lost);
      return;
    }
    var controls=document.querySelectorAll('#left button,#left input,#left textarea,#left select,#camBar button');
    for(var i=0;i<controls.length;i++)if(!controls[i].disabled){controls[i].disabled=true;controls[i].setAttribute('data-guest-boot-disabled','1');}
    var panel=document.createElement('section');panel.id='acsGuestFallback';panel.setAttribute('aria-label','تجربة محلية ثنائية الأبعاد');panel.setAttribute('data-engine-state','waiting');
    panel.innerHTML='<div class="guest-fallback-card"><div class="guest-fallback-controls"><h1 id="guestFallbackTitle">مخطط المبنى</h1>'
      +'<p id="acsGuestFallbackStatus" role="status">جارٍ تجهيز العرض ثلاثي الأبعاد. يمكنك استعراض المثال التوضيحي أدناه الآن.</p>'
      +'<div class="guest-fallback-actions" aria-label="أمثلة محلية"><button type="button" data-plan="apartment">عمارة 20 × 25 م</button><button type="button" data-plan="villa">فيلا</button><button type="button" data-plan="warehouse">مستودع</button><label for="guestFallbackFloor">الدور</label><select id="guestFallbackFloor"></select></div></div>'
      +'<section id="guestApartmentSheet"><p id="guestSheetFacts"></p>'
      +'<div id="guestInlinePlan" tabindex="0" role="region" aria-label="معاينة مخطط الدور"><img id="guestApartmentDrawing" decoding="async" alt=""></div>'
      // Review 2026-12-08 (FM-16): Apple's AR Quick Look only, so only on an iPhone or iPad.
      +(appleQuickLook()?'<a id="guestFallbackNative" class="guest-native-sample" rel="ar" href="/guest-plans/apartment-20x25.usdz" aria-label="فتح مجسّم المثال على الآيفون"><img src="/guest-plans/apartment-20x25-thumb.jpg" width="62" height="44" loading="lazy" decoding="async" alt=""></a>':'')
      +'<div class="guest-fallback-actions"><button type="button" id="guestSheetZoom" aria-pressed="false" aria-controls="guestInlinePlan">تكبير المخطط</button><a id="guestFullSheet" target="_blank" rel="noopener" aria-label="فتح المخطط الكامل وجدول الغرف في علامة تبويب جديدة">المخطط وجدول الغرف</a><a id="guestSheetDownload" download>تنزيل المخطط</a></div></section>'
      +'<div id="guestReferenceSheet">'
      +'<svg id="acsGuestFallbackPlan" xmlns="http://www.w3.org/2000/svg" role="img"></svg>'
      +'<div id="guestFallbackRooms" class="guest-fallback-actions" aria-label="تفاصيل الفراغات"></div>'
      +'<p id="acsGuestFallbackRoom" role="status"></p>'
      +'<button id="guestPlanDownload" type="button">تنزيل مخطط هذا الدور (SVG)</button></div>'
      // Round 4, E: the two ways to a design of one's own, each with what it needs. A local
      // draft can still be drawn from here (a new project opens the simplified studio when this
      // browser cannot run the 3D), so nothing here says that generation is unavailable.
      +'<div class="guest-fallback-actions guest-fallback-account"><a id="guestFallbackLocal" href="/?guest=1&amp;new=1">مسودة مبسطة على جهازك — بدون حساب</a><a id="guestFallbackSignin" href="/?signin=1">التصميم بالذكاء الاصطناعي — بعد تسجيل مجاني</a>'
      +'<button id="guestFallbackReload" type="button">إعادة محاولة العرض</button></div>'
      +'<p class="guest-fallback-note">المسودة المبسطة: تكتب وصف عمارتك السكنية أو مستودعك فيُرسم على جهازك، دون حساب ودون إرسال بيانات إلى الخادم. التصميم بالذكاء الاصطناعي: لأي مبنى، ويحتاج تسجيلًا مجانيًا، ومنه تفتح مشاريعك المحفوظة.</p></div>';
    document.body.appendChild(panel);
    var active = 'apartment';
    var floor = byId('guestFallbackFloor');
    var svg = byId('acsGuestFallbackPlan');
    var ns = 'http://www.w3.org/2000/svg';
    function setPlanZoom(enlarged) {
      var preview = byId('guestInlinePlan'), control = byId('guestSheetZoom');
      preview.classList.toggle('expanded-plan', enlarged);
      control.setAttribute('aria-pressed', String(enlarged));
      control.textContent = enlarged ? 'عرض المخطط كاملًا' : 'تكبير المخطط';
      if (enlarged) preview.focus({preventScroll:true});
    }
    byId('guestSheetZoom').addEventListener('click', function() {
      setPlanZoom(this.getAttribute('aria-pressed') !== 'true');
    });
    function renderPlan(){
      // The villa of the first page is its full sheet, not two rectangles (outside check, December 2026).
      var sheet = active !== 'warehouse', villa = active === 'villa';
      // A warehouse sample shows its zones only, and says so (round 4, H).
      byId('guestFallbackTitle').textContent = active === 'warehouse' ? 'مخطط مناطق مبسّط' : 'مخطط المبنى';
      byId('guestApartmentSheet').hidden = !sheet;
      byId('guestReferenceSheet').hidden = sheet;
      if (sheet) {
        var filename = villa ? 'villa-plan.svg' : 'apartment-floor-' + floor.value + '.svg';
        var path = (villa ? '/showcase/' : '/guest-plans/') + filename;
        var image = byId('guestApartmentDrawing'), native = byId('guestFallbackNative');
        byId('guestSheetFacts').textContent = villa ? 'فيلا بفناء داخلي ومسبح · أرض 25 × 36 م · الدور الأرضي فقط' : '3 أدوار · شقتان في كل دور';
        if (native) native.hidden = villa;
        image.alt = villa ? 'مخطط الدور الأرضي للفيلا التجريبية بأسماء الغرف ومقاساتها' : 'توزيع الشقتين في ' + floor.options[floor.selectedIndex].text + ' ضمن عمارة 20 × 25 مترًا';
        image.src = path.replace('.svg', '-preview.svg');
        setPlanZoom(false);
        byId('guestFullSheet').href = path;
        byId('guestSheetDownload').href = path;
        byId('guestSheetDownload').download = filename;
        return;
      }
      var sample = guestPlans[active];
      var level = sample.levels[floor.selectedIndex];
      var rooms = sample.rooms[level.template];
      var buttons = byId('guestFallbackRooms');
      var x0 = Math.min.apply(null,rooms.map(function(r){return r.rect[0];}));
      var z0 = Math.min.apply(null,rooms.map(function(r){return r.rect[1];}));
      var x1 = Math.max.apply(null,rooms.map(function(r){return r.rect[0]+r.rect[2];}));
      var z1 = Math.max.apply(null,rooms.map(function(r){return r.rect[1]+r.rect[3];}));
      var name = 'مستودع – مخطط مناطق مبسّط';
      svg.replaceChildren(); buttons.replaceChildren();
      svg.setAttribute('viewBox',[x0-1,z0-1,x1-x0+2,z1-z0+2].join(' '));
      svg.setAttribute('aria-label',name+' – حدود الفراغات بالمتر – '+floor.options[floor.selectedIndex].text);
      var meta=document.createElementNS(ns,'metadata');
      meta.textContent=JSON.stringify({revision_id:sample.revision,model_hash:sample.hash,level:level.index,units:'m',scope:'SPACE_BOUNDARIES_ONLY'});
      svg.append(meta);
      rooms.forEach(function(room,index){
        var box=room.rect;
        var rect=document.createElementNS(ns,'rect');
        ['x','y','width','height'].forEach(function(k,i){rect.setAttribute(k,box[i]);});
        rect.setAttribute('data-source-id',room.id);
        rect.setAttribute('fill',index%2?'#ded1b4':'#acd1d8');
        rect.setAttribute('stroke','#345269'); rect.setAttribute('stroke-width','0.08');
        var label=document.createElementNS(ns,'text');
        label.setAttribute('x',box[0]+box[2]/2); label.setAttribute('y',box[1]+box[3]/2);
        label.setAttribute('font-size','0.65'); label.setAttribute('text-anchor','middle');
        label.setAttribute('dominant-baseline','middle'); label.setAttribute('fill','#183047');
        label.textContent=room.name.split(' — ')[0];
        var detail=room.name+' · '+box[2]+' × '+box[3]+' م · '+(box[2]*box[3])+' م²';
        var button=document.createElement('button');
        button.type='button'; button.textContent=label.textContent; button.dataset.guestRoom=room.id;
        function select(){byId('acsGuestFallbackRoom').textContent=detail;}
        button.addEventListener('click',select); rect.addEventListener('click',select);
        label.addEventListener('click',select); buttons.append(button); svg.append(rect,label);
      });
      byId('acsGuestFallbackRoom').textContent='اختر فراغًا من المخطط أو من أسماء الفراغات لعرض أبعاده.';
    }
    function setPlan(key){
      active=key; floor.replaceChildren();
      var levels = key === 'apartment' ? [{index:0,name:'الأرضي'},{index:1,name:'الأول'},{index:2,name:'الثاني'}] : key === 'villa' ? [{index:0,name:'الأرضي'}] : guestPlans[key].levels;
      levels.forEach(function(level){
        var option=document.createElement('option'); option.value=level.index;
        option.textContent=level.name || (level.index===0?'الأرضي':'الدور '+level.index);
        floor.append(option);
      });
      panel.querySelectorAll('[data-plan]').forEach(function(button){button.setAttribute('aria-pressed',String(button.dataset.plan===key));});
      renderPlan();
    }
    panel.querySelectorAll('[data-plan]').forEach(function(button){button.addEventListener('click',function(){setPlan(button.dataset.plan);});});
    floor.addEventListener('change',renderPlan);
    byId('guestPlanDownload').addEventListener('click',function(){
      var url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml;charset=utf-8'}));
      var link=document.createElement('a'); link.href=url; link.download='acs-'+active+'-F'+floor.value+'.svg';
      panel.append(link); link.click(); link.remove(); setTimeout(function(){URL.revokeObjectURL(url);},1000);
    });
    setPlan(active);
    byId('guestFallbackReload').addEventListener('click',function(){location.reload();});
    function failure(message){var status=byId('acsGuestFallbackStatus');if(status){status.textContent=message;status.setAttribute('role','alert');panel.setAttribute('data-engine-state','unavailable');}}
    // What he asked for on the first page, before the 3D failed or after it: the sample villa's plan, or
    // his own description. While the 3D may still open, the studio does it (guest-workspace.js introCard).
    var intro=window.ACS_LANDING||{};
    function asked(action){
      if(panel.getAttribute('data-engine-state')!=='unavailable'||byId('acsGuestFallback')!==panel)return;
      intro.pending=null;
      if(intro.words&&!intro.old&&intro.carry){intro.carry(intro.words);intro.keep("");intro.words="";}   // the simple studio finds what he wrote
      if(action==='sample')setPlan('villa');
      else if(action==='try')location.assign('/?guest=1&new=1');
    }
    intro.left=asked;
    window.ACS.guestFallbackFailed=function(lost){failure((lost?'لم تصل كل ملفات العرض ثلاثي الأبعاد، '+LOST+'أعد المحاولة. ':'تعذّر تشغيل العرض ثلاثي الأبعاد في هذا المتصفح. ')+'يمكنك تكبير مخطط كل دور وتنزيله.');asked(intro.pending);};
    if(failed)window.ACS.guestFallbackFailed(lost);
  }
  // A guest sees the loading card (then, if need be, the read-only schematic) as
  // soon as the HTML is parsed. DOMContentLoaded waits for the whole static module
  // graph: about 4 s later on a slow phone link. guestFallback is idempotent, so the
  // normal entry path at DOMContentLoaded finds the card already there.
  if(window.ACS.guest&&document.readyState==='loading'){
    document.addEventListener('readystatechange',function early(){
      if(document.readyState==='loading')return;
      document.removeEventListener('readystatechange',early);
      if(byId('login')&&!window.ACS.guestWorkspaceReady)guestFallback();
    });
  }
  window.ACS.finishGuestBoot=function(){
    window.ACS.guestWorkspaceReady=true;
    var panel=byId('acsGuestFallback');if(panel)panel.remove();
    document.body.classList.remove('acs-guest-fallback-active');
    document.querySelectorAll('[data-guest-boot-disabled]').forEach(function(control){control.disabled=false;control.removeAttribute('data-guest-boot-disabled');});
  };
  // Signing in is this file's work, but his projects are drawn by the page's own module
  // (ui/connected-workspace.mjs answers acs:authenticated at once by adding acs-connected). When that
  // module never ran, he was left on the old local panel: no projects, dead buttons, not a word.
  function workspaceMissing(){
    if(document.body.classList.contains('acs-connected')||byId('acsWorkspaceMissing'))return;
    var box=document.createElement('section'),title=document.createElement('h1'),why=document.createElement('p'),row=document.createElement('div');
    box.id='acsWorkspaceMissing';box.setAttribute('role','alert');box.setAttribute('aria-labelledby','acsWorkspaceMissingTitle');
    title.id='acsWorkspaceMissingTitle';title.tabIndex=-1;title.textContent='لم تُفتح صفحة مشاريعك';
    var left=window.ACS_AUTH?window.ACS_AUTH.keepHere():0;
    why.textContent=(mainLost?'لم تصل كل ملفات الصفحة، '+LOST+'أعد المحاولة. ':'تعذّر تشغيل الصفحة. أعد المحاولة، وإن تكرّر ذلك فجرّب متصفحًا آخر. ')+'مشاريعك المحفوظة في حسابك كما هي'+
      (left?'، ووصفك الذي كتبته محفوظ في هذا التبويب حتى الساعة '+new Date(Date.now()+left).toLocaleTimeString('ar-SA-u-nu-latn',{hour:'numeric',minute:'2-digit'})+'.':'.');
    [['acsWorkspaceAgain','إعادة المحاولة',function(){location.reload();}],
     ['acsWorkspaceLeave','خروج',function(){var out=byId('acsLogout');if(out)out.click();}]].forEach(function(item){
      var b=document.createElement('button');b.type='button';b.id=item[0];b.textContent=item[1];b.addEventListener('click',item[2]);row.append(b);
    });
    box.append(title,why,row);document.body.append(box);
    document.body.classList.add('acs-workspace-missing');
    title.focus();
  }
  function enter(identity){
    identity=identity||{};
    var nm=String(identity.name||'عميل').trim()||'عميل';
    if(identity.mode==='local'){
      try{ localStorage.setItem('acs_user', nm); }catch(e){}
    }
    if(identity.session) window.ACS.authSession=identity.session;
    if(identity.project){
      window.ACS.project=identity.project;
      window.ACS.projectId=identity.project.id||null;
    }
    var contact=byId('acsContact');
    if(contact&&contact.open)contact.close();
    byId('login').removeAttribute('role');
    byId('login').classList.add('acs-hidden');
    byId('left').classList.remove('acs-hidden');
    byId('who').textContent=nm;
    document.body.classList.add('acs-entered');
    if(identity.mode==='guest')guestFallback();
    if(window.ACS_AUTH&&window.ACS_AUTH.addLogout&&identity.mode==='supabase')
      window.ACS_AUTH.addLogout();
    if(window.innerWidth<=820 && window.ACS.setProjectPanelOpen)
      window.ACS.setProjectPanelOpen(identity.mode!=='guest');
    if(identity.mode==='local'){
      if(window.ACS.ready && window.ACS.showExample) window.ACS.showExample();
      else window.ACS.pending='example';
    }
    document.dispatchEvent(new CustomEvent(identity.mode==='guest'?'acs:guest':'acs:authenticated',{detail:{mode:identity.mode}}));
    if(identity.mode==='supabase')workspaceMissing();
  }
  function initMobileNavigation(){
    var panel=byId('left'), toggle=byId('panelToggle');
    var tools=byId('camBar'), more=byId('mobileToolsToggle'), close=byId('projectPanelClose');
    if(!panel || !toggle || !tools || !more || !close) return;
    function mobile(){return window.innerWidth<=820;}
    function projectOpen(open){
      if(open) toolsOpen(false);
      panel.classList.toggle('open',!!open);
      toggle.setAttribute('aria-expanded',String(!!open));
      panel.inert=mobile() && !open;
    }
    function toolsOpen(open){
      if(open) projectOpen(false);
      tools.classList.toggle('mobile-open',!!open);
      more.setAttribute('aria-expanded',String(!!open));
      tools.inert=mobile() && !open;
    }
    window.ACS.setProjectPanelOpen=projectOpen;
    toggle.addEventListener('click',function(){projectOpen(!panel.classList.contains('open'));});
    close.addEventListener('click',function(){projectOpen(false);toggle.focus();});
    more.addEventListener('click',function(){
      var open=!tools.classList.contains('mobile-open');
      toolsOpen(open);
      if(open){var first=tools.querySelector('button');if(first) first.focus();}
    });
    tools.addEventListener('click',function(e){
      var button=e.target.closest('button');
      if(!mobile() || !button) return;
      toolsOpen(false);
      if(button.id==='cbClip') projectOpen(true);
      else more.focus();
    });
    document.addEventListener('keydown',function(e){
      if(e.key!=='Escape' || !mobile()) return;
      if(tools.classList.contains('mobile-open')){
        toolsOpen(false);more.focus();
      }else if(panel.classList.contains('open')){
        projectOpen(false);toggle.focus();
      }
    });
    var wasMobile=mobile();
    window.addEventListener('resize',function(){
      if(mobile()===wasMobile) return;
      wasMobile=mobile();
      toolsOpen(false);
      projectOpen(panel.classList.contains('open'));
    });
    toolsOpen(false);projectOpen(false);
  }
  function fallbackLocalOnly(){
    var b=byId('lgGo'); if(!b) return;
    var local=location.hostname==='127.0.0.1'||location.hostname==='localhost'||location.hostname==='::1';
    if(!local){
      b.disabled=true;
      var hint=b.parentElement&&b.parentElement.querySelector('.hint');
      if(hint) hint.textContent='تعذّر تحميل خدمة تسجيل الدخول. أعد تحميل الصفحة.';
      return;
    }
    b.addEventListener('click',function(){
      enter({mode:'local',name:(byId('lgName').value||'عميل').trim()});
    });
  }
  function loadAuth(){
    if(window.ACS_AUTH&&window.ACS_AUTH.init){ window.ACS_AUTH.init(enter); return; }
    fallbackLocalOnly();
  }
  function init(){
    initMobileNavigation();
    loadAuth();
    var rl=byId('engineWarnReload');
    if(rl) rl.addEventListener('click', function(){ location.reload(); });
    setTimeout(function(){
      // Account entry and connected review intentionally do not mount the local
      // WebGL engine. Its readiness watchdog belongs only to local studio routes.
      var localEngine=window.ACS.guest||(window.ACS_AUTH&&window.ACS_AUTH.isLocalTestHost());
      if(localEngine&&!window.ACS.ready){
        if(window.ACS.guest&&window.ACS.guestBootFailure){
          if(window.ACS.guestBootSaid)return;
          if(window.ACS.guestBootSlow&&!codeFailed())window.ACS.guestBootSlow();
          else window.ACS.guestBootFailure();
          return;
        }
        var w=byId('engineWarn');
        if(w){ w.classList.remove('acs-hidden'); }
      }
    }, 12000);
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
