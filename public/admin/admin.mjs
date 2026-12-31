/* public/admin/admin.mjs: the owner's private admin page.

   Reads the site's own Supabase session (the one public/app/boot/engine-guard.js
   keeps in localStorage), renews it the same way when it is about to end, and
   asks the engine (window.ACS_API.configured, the site's single API origin) for
   /admin/overview. The engine answers 404 to anyone not listed in
   ACS_ADMIN_USER_IDS; the page then shows only the account's own id. Every value
   from the server is written as text, never as HTML. */

const SESSION_KEY = "acs_supabase_session_v1";
const TIMEOUT_MS = 45000;
const $ = (id) => document.getElementById(id);

let refreshFlight = null;
let retryTimer = null;
let loading = false;

/* ── the session ─────────────────────────────────────────────────────────── */
function validSession(s) {
  return !!(s && typeof s.access_token === "string" && s.access_token && typeof s.refresh_token === "string"
    && s.refresh_token && s.user && typeof s.user.id === "string" && s.user.id);
}

function loadSession() {
  try {
    const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    return validSession(s) ? s : null;
  } catch (e) {
    return null;
  }
}

function saveSession(s) {
  if (!validSession(s)) return null;
  let expires = Number(s.expires_at || 0);
  if (!expires && Number(s.expires_in) > 0) expires = Math.floor(Date.now() / 1000) + Number(s.expires_in);
  const meta = s.user.user_metadata || {};
  const slim = {
    access_token: s.access_token, refresh_token: s.refresh_token, expires_at: Number.isFinite(expires) ? expires : 0,
    user: { id: s.user.id, email: s.user.email || "", user_metadata: { name: meta.name || meta.full_name || "" } },
  };
  try { localStorage.setItem(SESSION_KEY, JSON.stringify(slim)); } catch (e) { /* the page still works this once */ }
  return slim;
}

function apiBase() {
  const a = window.ACS_API;
  return a && typeof a.configured === "string" ? a.configured.replace(/\/+$/, "") : "";
}

async function call(path, { method = "GET", body, token } = {}) {
  const base = apiBase();
  if (!base) throw Object.assign(new Error("no api"), { status: 0 });
  const headers = { accept: "application/json" };
  if (token) headers.authorization = "Bearer " + token;
  if (body !== undefined) headers["content-type"] = "application/json";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(base + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store", credentials: "omit", redirect: "error", signal: controller.signal,
    });
    let data = null;
    try { data = JSON.parse(await res.text()); } catch (e) { data = null; }
    return { status: res.status, data };
  } catch (e) {
    throw Object.assign(new Error("network"), { status: 0 });
  } finally {
    clearTimeout(timer);
  }
}

/* The same renewal as engine-guard's freshSession: a token with less than a
   minute left (or ``least`` seconds) is renewed; if another tab already renewed it, that one is used. */
async function freshSession(least = 60) {
  const s = loadSession();
  if (!s) return null;
  if (Number(s.expires_at) > Math.floor(Date.now() / 1000) + least) return s;
  if (refreshFlight) return refreshFlight;
  const token = s.refresh_token;
  refreshFlight = (async () => {
    try {
      const { status, data } = await call("/v1/auth/refresh", { method: "POST", body: { refresh_token: token } });
      const current = loadSession();
      if (current && current.refresh_token !== token) return current;
      if (status >= 200 && status < 300 && data && typeof data === "object") {
        const saved = saveSession(data);
        if (saved) return saved;
      }
      if (status === 400 || status === 401 || status === 403) return null;
      throw Object.assign(new Error("refresh"), { status: status || 0 });
    } finally {
      refreshFlight = null;
    }
  })();
  return refreshFlight;
}

/* ── formatting ──────────────────────────────────────────────────────────── */
function usd(cents) {
  if (typeof cents !== "number" || !Number.isFinite(cents)) return "—";
  const v = cents / 100;
  const text = Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return (v < 0 ? "-$" : "$") + text;
}

function dollars(value) {
  return typeof value === "number" || typeof value === "string" ? usd(Number(value) * 100) : "—";
}

function when(iso) {
  if (typeof iso !== "string" || !iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("ar-u-nu-latn", { dateStyle: "medium", timeStyle: "short" });
}

function whenUtc(iso) {
  const d = new Date(typeof iso === "string" ? iso : NaN);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("ar-u-nu-latn", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC";
}

function count(n) {
  return typeof n === "number" && Number.isFinite(n) ? n.toLocaleString("ar-u-nu-latn") : "—";
}

function ago(minutes) {
  if (typeof minutes !== "number") return "";
  if (minutes < 1) return "قبل أقل من دقيقة";
  const since = (n, one, two, few, many) => "منذ " + (n === 1 ? one : n === 2 ? two : n <= 10 ? count(n) + " " + few : count(n) + " " + many);
  if (minutes < 60) return since(Math.floor(minutes), "دقيقة واحدة", "دقيقتين", "دقائق", "دقيقة");
  if (minutes < 1440) return since(Math.floor(minutes / 60), "ساعة واحدة", "ساعتين", "ساعات", "ساعة");
  return since(Math.floor(minutes / 1440), "يوم واحد", "يومين", "أيام", "يومًا");
}

const yes = (v) => (v ? "نعم" : "لا");

/* ── building blocks (text only) ─────────────────────────────────────────── */
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function num(text) {
  const span = el("span", "num", text);
  span.dir = "ltr";
  return span;
}

function stats(rows) {
  const dl = el("dl", "stats");
  for (const [label, value, note] of rows) {
    const item = el("div", "stat");
    item.append(el("dt", null, label));
    const dd = el("dd");
    dd.append(typeof value === "string" ? num(value) : value);
    if (note) dd.append(el("span", "note", note));
    item.append(dd);
    dl.append(item);
  }
  return dl;
}

function meter(value, max, label) {
  const wrap = el("div", "meter-row");
  const m = document.createElement("meter");
  m.min = 0;
  m.max = max > 0 ? max : 1;
  m.value = Math.max(0, Math.min(Number(value) || 0, m.max));
  m.low = m.max * 0.7;
  m.high = m.max * 0.9;
  m.optimum = 0;
  m.setAttribute("aria-label", label);
  wrap.append(m);
  return wrap;
}

function notice(text, kind = "warn") {
  return el("p", "notice " + kind, text);
}

function table(headers, rows) {
  const wrap = el("div", "table-wrap");
  const t = el("table");
  const head = el("tr");
  for (const h of headers) head.append(el("th", null, h));
  const thead = el("thead");
  thead.append(head);
  const tbody = el("tbody");
  for (const row of rows) {
    const tr = el("tr");
    row.forEach((cell, i) => {
      const td = el("td");
      if (i === row.length - 1) td.append(num(cell)); else td.textContent = cell;
      tr.append(td);
    });
    tbody.append(tr);
  }
  t.append(thead, tbody);
  wrap.append(t);
  return wrap;
}

function fill(id, ...nodes) {
  const box = $(id);
  box.replaceChildren(...nodes.filter(Boolean));
}

/* ── the sections ────────────────────────────────────────────────────────── */
const MODEL_OTHER = "أخرى";

function byModel(part, title) {
  if (!part) return null;
  const box = el("div", "sub");
  box.append(el("h3", null, title));
  box.append(stats([["الإجمالي", usd(part.total_cents), "منذ " + whenUtc(part.from)]]));
  const rows = (part.by_model || []).map((r) => [r.model === "other" ? MODEL_OTHER : r.model, usd(r.cents)]);
  box.append(rows.length ? table(["النموذج", "التكلفة"], rows) : el("p", "subtle", "لا تكلفة مسجّلة في هذه الفترة."));
  return box;
}

function outLink(text, url) {
  const link = el("a", null, text);
  link.href = typeof url === "string" && url.startsWith("https://") ? url : "#";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function renderAnthropic(a) {
  const nodes = [];
  const LATE = a.daily ? "يصل تقرير Anthropic اليومي بعد نهاية اليوم بتوقيت UTC" : "يتأخر تقرير Anthropic من 4 إلى 24 ساعة";
  const refreshed = a.refreshed_at ? when(a.refreshed_at) : "لم تصل بيانات بعد";
  const estimate = "تقديري — آخر تحديث من Anthropic: " + refreshed;
  if (a.balance) {
    const hero = el("div", "hero");
    hero.append(el("span", "hero-label", "المتبقي"));
    hero.append(num(a.remaining_cents === null ? "—" : usd(a.remaining_cents)));
    hero.append(el("span", "hero-note", estimate));
    nodes.push(hero);
    const rows = [["الرصيد المُدخل", usd(a.balance.cents), "بتاريخ " + when(a.balance.as_of)]];
    if (a.since) rows.push(["المصروف منذ ذلك التاريخ", usd(a.since.total_cents), "حتى آخر تحديث من Anthropic"]);
    nodes.push(stats(rows));
    if (a.since && a.since.pending) nodes.push(notice("لم تصل بعد تكاليف ما بعد تاريخ الرصيد: " + LATE + "، فالمتبقي الآن أقل مما يظهر.", "info"));
    if (a.since && a.since.day_start) nodes.push(notice("التقرير يومي، فحُسب الصرف من بداية يوم قراءة الرصيد بتوقيت UTC؛ قد يكون المتبقي الفعلي أعلى قليلًا.", "info"));
    if (a.since && a.since.clamped) nodes.push(notice("تاريخ الرصيد أقدم مما يغطيه تقرير التكلفة؛ حُسب الصرف من أول يوم متاح.", "info"));
  } else {
    nodes.push(notice("لم يُدخل رصيد بعد. أدخل الرصيد الذي تعرضه صفحة الفوترة ووقت قراءته، فيحسب المتبقي منه.", "info"));
    nodes.push(el("p", "subtle", estimate));
  }
  for (const e of a.errors || []) {
    const p = notice(e.message || "تعذّر قراءة تقرير التكلفة.");
    if (e.code === "ADMIN_KEY_MISSING" || e.code === "ADMIN_KEY_REJECTED" || e.code === "ADMIN_COST_UNAVAILABLE") p.append(" ", outLink("إنشاء مفتاح Admin ↗", a.admin_keys_url));
    if (e.code === "ADMIN_COST_UNAVAILABLE") p.append(" ", outLink("إعدادات المنظمة ↗", a.org_settings_url));
    nodes.push(p);
  }
  if (a.daily) nodes.push(notice("تقرير التكلفة المتاح لمنظمتك يومي: تظهر تكلفة كل يوم بعد نهايته بتوقيت UTC (الثالثة فجرًا بتوقيت السعودية)، فلا تظهر تكلفة اليوم قبل ذلك.", "info"));
  nodes.push(byModel(a.today, "اليوم حسب النموذج"));
  nodes.push(byModel(a.month, "هذا الشهر حسب النموذج"));
  nodes.push(el("p", "subtle", "المبالغ بعد الخصومات وقبل خصم الأرصدة الترويجية، و" + LATE + ". لا تعرض Anthropic الرصيد المتبقي عبر واجهتها، فهو تقدير من الرصيد الذي أدخلته."));
  fill("anthropic", ...nodes);
  if (typeof a.billing_url === "string" && a.billing_url.startsWith("https://")) $("billingLink").href = a.billing_url;
  return (a.errors || []).find((e) => e.code === "ADMIN_COST_THROTTLED");
}

function renderDesigner(d) {
  const nodes = [];
  if (d.error) nodes.push(notice(d.error.message));
  if (typeof d.committed_24h_cents === "number") {
    nodes.push(stats([["آخر 24 ساعة على السقف اليومي", usd(d.committed_24h_cents) + " / " + usd(d.daily_cap_cents),
      "الجلسات الجارية تُحسب بحدها الأعلى؛ تصاميم الحسابات المستثناة لا تُحسب"]]));
    nodes.push(meter(d.committed_24h_cents, d.daily_cap_cents, "الصرف على السقف اليومي"));
  }
  const day = d.day, month = d.month;
  if (day && month) {
    nodes.push(stats([
      ["تصاميم آخر 24 ساعة", count(day.designs), "صرفت " + usd(day.spent_cents) + " لكل الحسابات"],
      ["تصاميم هذا الشهر", count(month.designs), "صرفت " + usd(month.spent_cents)],
      ["متوسط تكلفة التصميم", month.average_cents === null ? "—" : usd(month.average_cents), "للتصاميم المنتهية هذا الشهر"],
      ["تعمل الآن", count(day.running)],
      ["لم تكتمل", count(day.failed) + " / " + count(month.failed), "آخر 24 ساعة / هذا الشهر"],
    ]));
  }
  nodes.push(designCosts(d.designs));
  fill("designer", ...nodes);
}

/* Audit BR-10: each design of the month with its cost, and the accounts by spend. */
const DESIGN_STATES = { running: "يعمل الآن", unconfirmed: "لم يكتمل", ended: "انتهى" };

function who(row) {
  const id = typeof row.account === "string" ? row.account : "—";
  return row.excluded ? id + " (مستثنى)" : id;
}

function designCosts(x) {
  if (!x || !Array.isArray(x.rows)) return null;
  const box = el("div", "sub");
  box.append(el("h3", null, "تكلفة كل تصميم هذا الشهر"));
  if (!x.rows.length) {
    box.append(el("p", "subtle", "لا تصاميم هذا الشهر."));
    return box;
  }
  box.append(table(["الوقت", "الحساب", "المشروع", "الحالة", "التكلفة"], x.rows.map((r) => [
    whenUtc(r.created_at + "Z"), who(r), typeof r.project === "string" ? r.project : "—",
    DESIGN_STATES[r.state] || "—", usd(r.cost_cents)])));
  if (x.total > x.rows.length) box.append(el("p", "subtle", "يظهر أحدث " + count(x.rows.length) + " من " + count(x.total) + " تصميمًا."));
  box.append(el("h3", null, "الحسابات حسب تكلفة تصاميمها هذا الشهر"));
  box.append(table(["الحساب", "التصاميم", "التكلفة"], (x.accounts || []).map((a) => [who(a), count(a.designs), usd(a.spent_cents)])));
  if (x.accounts_total > (x.accounts || []).length) box.append(el("p", "subtle", "يظهر أعلى " + count(x.accounts.length) + " من " + count(x.accounts_total) + " حسابًا."));
  box.append(el("p", "subtle", "الحساب والمشروع بأول 8 أحرف من معرّفهما. «مستثنى»: حساب المالك أو الاختبار، لا يُحسب على السقف اليومي. التكلفة ما سجّلته Anthropic للجلسة حتى الآن."));
  return box;
}

function renderPhotoreal(p) {
  const nodes = [];
  const l = p.ledger;
  if (l) {
    nodes.push(stats([["آخر 24 ساعة على السقف اليومي", dollars(l.counted_24h_usd) + " / " + dollars(p.daily_cap_usd),
      "كما يحسبه السقف: الحسابات المستثناة لا تُحسب"]]));
    nodes.push(meter(Number(l.counted_24h_usd), Number(p.daily_cap_usd), "الصرف على السقف اليومي"));
    nodes.push(stats([
      ["كل الصور المرسلة آخر 24 ساعة", dollars(l.spend_24h_usd)],
      ["اليوم (UTC)", dollars(l.spend_today_usd)],
      ["هذا الشهر", dollars(l.spend_month_usd)],
      ["صور هذا الشهر", count(l.images_month)],
      ["ألبومات هذا الشهر", count(l.albums_month)],
      ["فيديو هذا الشهر", count(l.videos_month)],
    ]));
  } else {
    nodes.push(notice("سجلّ الصور في قاعدة البيانات غير متاح الآن (انظر قسم الاستخدام).", "info"));
  }
  nodes.push(stats([["أرسلها هذا الخادم آخر 24 ساعة", dollars(p.process_24h_usd), "منذ آخر تشغيل للخادم"]]));
  fill("photoreal", ...nodes);
}

const KINDS = {
  design: "تصميم كامل", generate: "توليد سريع", read_plan: "قراءة مخطط", chat_edit: "تعديل بالمحادثة",
  read_brief: "قراءة وصف", other: "أخرى",
};
// FB-15: a quick generation whose saved draft its own review blocks ends FAILED with
// this code: never counted as a finished generation, nor against the account's limit.
const CODE_NAMES = { PLAN_NEEDS_REPAIR: "مسودة محفوظة تحتاج إصلاحًا، لا تُحسب توليدًا مكتملًا" };

function renderUsage(u, dbError) {
  const nodes = [];
  if (dbError) {
    nodes.push(notice(dbError.message));
    if (dbError.sql) {
      nodes.push(el("p", "subtle", "شغّل هذا السطر في محرر SQL في Supabase ثم حدّث الصفحة:"));
      const pre = el("pre", "sql");
      pre.append(el("code", null, dbError.sql));
      pre.dir = "ltr";
      nodes.push(pre);
    }
  }
  if (u) {
    const a = u.accounts || {}, pr = u.projects || {}, d = u.designs || {}, q = u.quick || {}, r = u.references;
    const tiles = [
      ["الحسابات", count(a.total), "نشطة آخر 7 أيام: " + count(a.active_7d)],
      ["المشاريع", count(pr.total), "جديدة آخر 7 أيام: " + count(pr.new_7d)],
      ["تصاميم مكتملة", count(d.finished), "هذا الشهر " + count(d.finished_month) + " · اليوم " + count(d.finished_today)],
      ["تصاميم تعمل الآن", count(d.running)],
      ["توليد سريع مكتمل", count(q.finished), "هذا الشهر " + count(q.finished_month) + " · اليوم " + count(q.finished_today)],
    ];
    if (r) tiles.push(["تصاميم مرجعية", count(r.example + r.member), "أمثلة ACS: " + count(r.example) + " · من الأعضاء: " + count(r.member)]);
    nodes.push(stats(tiles));
    const rows = (u.failures_7d || []).map((f) => [KINDS[f.kind] || f.kind, CODE_NAMES[f.code] ? CODE_NAMES[f.code] + " (" + String(f.code) + ")" : String(f.code), count(f.count)]);
    nodes.push(el("h3", null, "الإخفاقات آخر 7 أيام حسب الرمز"));
    nodes.push(rows.length ? table(["النوع", "الرمز", "العدد"], rows) : el("p", "subtle", "لا إخفاقات في آخر 7 أيام."));
  }
  fill("usage", ...nodes);
}

/* «رحلة المستخدم» (review finding 22, acs_journey): how many anonymous ids reached each
   step, per surface, and the share of those at the step before who reached it too. */
const JOURNEY_STEPS = {
  visited: "زيارة الصفحة", brief_started: "بدء الوصف", preview_shown: "رؤية المعاينة", plan_drawn: "رسم المخطط", saved: "الحفظ أو الاعتماد",
};
const JOURNEY_SIDES = { visitor: "الزوار دون حساب", workspace: "مساحة العمل بحساب" };

/* The outside accounts opened in a window, from the accounts and projects themselves. */
const JOURNEY_ACCOUNTS = {
  signed_up: "سجّلوا", started: "بدؤوا تصميمًا", version: "عندهم نسخة محفوظة", approved: "اعتمدوا مخططًا",
};

/* This browser opened the owner's page, so its later steps are ours, not a visitor's
   (public/app/core/journey.mjs OURS_KEY). */
function markOurBrowser() {
  try { localStorage.setItem("acs_journey_ours_v1", "1"); } catch (e) { /* storage closed: the accounts still tell */ }
}

function percent(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("ar-u-nu-latn", { maximumFractionDigits: 1 }) + "%" : "—";
}

function sqlBlock(sql) {
  const pre = el("pre", "sql");
  pre.append(el("code", null, sql));
  pre.dir = "ltr";
  return pre;
}

/* What the journey figures count (FB-03): from the trial's start, and without the
   owner's and test accounts only when the server names some; when it names none
   («*» or an empty list), the line says they are counted. */
function journeyScope(j) {
  const from = "الأرقام منذ بداية التجربة " + String(j.since).slice(0, 10);
  return j.excluded > 0
    ? from + "، ولا تُحسب فيها حسابات المالك والاختبار (" + count(j.excluded) + ") ولا هذا المتصفح."
    : from + "، وتُحسب فيها حسابات المالك والاختبار أيضًا: قائمة ACS_DESIGNER_USER_IDS في Render لا تذكر أيّ حساب منها.";
}

function savedLine(w) {
  const unsigned = typeof w.unsigned === "number" && w.unsigned > 0
    ? " (منها " + count(w.unsigned) + " من مساحة العمل بلا حساب مُتحقَّق منه)" : "";
  return "منذ آخر تشغيل للخادم: حُفظت " + count(w.stored) + " خطوة، ولم تُحفظ " + count(w.dropped) + unsigned + ".";
}

function renderJourney(j, dbError) {
  const nodes = [];
  const w = (j && j.writer) || {};
  if (w.message) nodes.push(notice(w.message, w.state === "active" ? "info" : "warn"));
  const cleanup = w.cleanup;
  if (cleanup && cleanup.state === "ok") {
    nodes.push(el("p", "subtle", "آخر تنظيف دوري لخطوات الاستخدام قبل " + count(cleanup.minutes)
      + " د. عدد السجلات المحذوفة " + count(cleanup.expired) + "."));
  } else if (cleanup && cleanup.state === "limit") {
    nodes.push(notice("بلغ التنظيف الدوري حد الدفعات. عدد السجلات المحذوفة " + count(cleanup.expired)
      + ". ستُفحص السجلات المتبقية في الدورة التالية.", "warn"));
  } else if (cleanup && cleanup.state === "error") {
    nodes.push(notice("تعذّر إتمام التنظيف الدوري. تحقّق من اتصال قاعدة البيانات وإعداد مفتاح الكتابة.", "warn"));
  } else if (cleanup && cleanup.state === "off") {
    nodes.push(notice("التنظيف الدوري متوقف لعدم اكتمال إعدادات كتابة الرحلة.", "warn"));
  }
  if (w.sql) {
    nodes.push(el("p", "subtle", "شغّل هذا السطر في محرر SQL في Supabase ثم حدّث الصفحة (فيه بصمة المفتاح لا المفتاح):"));
    nodes.push(sqlBlock(w.sql));
  }
  if (w.key_set && (w.stored || w.dropped)) nodes.push(el("p", "subtle", savedLine(w)));
  if (dbError) {
    nodes.push(notice("قاعدة البيانات غير متاحة الآن (انظر قسم الاستخدام).", "info"));
  } else if (j && j.error) {
    nodes.push(notice(j.error.message));
    if (j.error.sql) nodes.push(sqlBlock(j.error.sql));
  } else if (j && j.since) {
    nodes.push(el("p", "subtle", journeyScope(j)));     // after the error check: never above it
  }
  for (const win of (j && j.windows) || []) {
    nodes.push(el("h3", null, "آخر " + count(win.days) + (win.days > 10 ? " يومًا" : " أيام")));
    if (win.accounts) {
      nodes.push(el("h4", null, "حسابات جديدة من خارج الفريق"));
      nodes.push(table(["الحسابات", "العدد"],
        Object.keys(JOURNEY_ACCOUNTS).map((k) => [JOURNEY_ACCOUNTS[k], count(win.accounts[k])])));
    }
    for (const side of Object.keys(JOURNEY_SIDES)) {
      const s = win.surfaces && win.surfaces[side];
      if (!s) continue;
      nodes.push(el("h4", null, JOURNEY_SIDES[side] + " · " + count(s.ids) + " معرّفًا مجهولًا"));
      if (!s.ids) { nodes.push(el("p", "subtle", "لا خطوات في هذه المدة.")); continue; }
      nodes.push(table(["الخطوة", "من الخطوة السابقة", "معرّفات وصلت"],
        (s.steps || []).map((st) => [JOURNEY_STEPS[st.step] || String(st.step), percent(st.from_previous_pct), count(st.ids)])));
      const failures = (s.failures || []).map((f) => [String(f.code), count(f.events), count(f.ids)]);
      nodes.push(failures.length
        ? table(["رمز الإخفاق", "المرات", "معرّفات"], failures)
        : el("p", "subtle", "لا إخفاقات في هذه المدة."));
    }
  }
  nodes.push(el("p", "subtle", "يحفظ المتصفح المعرّف العشوائي 30 يومًا. لا تتضمن الأحداث الأسماء أو الأوصاف. تُحذف الأحداث التي تجاوز عمرها 180 يومًا على دفعات عند تسجيل الأحداث وكل ساعة أثناء تشغيل الخادم وضبط الكتابة. قد يتأخر الحذف عند التعطل أو تراكم السجلات. لا تُرسل الخطوات من متصفح يطلب عدم التتبع أو من متصفح آلي."));
  fill("journey", ...nodes);
}

/* «دفتر الإنفاق اليوم» (FB-02, acs_spend_ledger): the UTC day's money per paid path
   (it turns at 03:00 Saudi time) against its limit, the public total, the owner/QA
   bucket apart, and the 50% and 80% alerts. Booked = settled + still held; a held
   reservation is a run's ceiling. And whether the server watches designs no page follows. */
const SPEND_ALERT = { 50: "تجاوز 50٪", 80: "تجاوز 80٪" };

function spendRow(s) {
  const state = s.alert ? SPEND_ALERT[s.alert] : "—";
  const held = s.open ? usd(s.open_cents) + " (" + count(s.open) + ")" : "—";
  // The path's line: members waiting now / places taken today (a place lapses after two minutes without a retry).
  const line = s.waiting_now || s.waiting_today ? count(s.waiting_now || 0) + " / " + count(s.waiting_today || 0) : "—";
  return [s.label, usd(s.settled_cents), held, usd(s.cap_cents), state, s.percent === null ? "—" : s.percent + "%", line];
}

function renderSpend(x, dbError) {
  const nodes = [];
  const w = (x && x.writer) || {};
  if (w.message) nodes.push(notice(w.message, w.sql || !w.key_set ? "warn" : "info"));
  if (w.sql) nodes.push(sqlBlock(w.sql));
  if (dbError && !(x && x.scopes && x.scopes.length)) {
    nodes.push(notice("قاعدة البيانات غير متاحة الآن (انظر قسم الاستخدام).", "info"));
  } else if (x && x.error) {
    nodes.push(notice(x.error.message));
  }
  const scopes = (x && x.scopes) || [];
  if (scopes.length) {
    nodes.push(el("p", "subtle", "يوم الدفتر " + String(x.day || "").slice(0, 10)
      + "، ويتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية. المحجوز: سقف كل طلب جارٍ حتى تُعرف تكلفته. لا يبدأ طلب مدفوع إذا تجاوز المصروف والمحجوز وسقفه حدَّ مساره أو المجموع."));
    const total = scopes.find((s) => s.scope === "total");
    if (total) nodes.push(meter(total.counted_cents, total.cap_cents, "المجموع العام من حده اليومي"));
    nodes.push(table(["المسار", "المصروف", "المحجوز (طلبات جارية)", "الحد اليومي", "التنبيه", "من الحد", "في الانتظار الآن / اليوم"],
      scopes.map(spendRow)));
    const unknown = scopes.filter((s) => s.scope !== "total" && s.unknown > 0);
    if (unknown.length) {
      nodes.push(el("p", "subtle", "طلبات لم تُعرف تكلفتها فبقيت محسوبة بسقفها: "
        + unknown.map((s) => s.label + " " + count(s.unknown)).join("، ") + "."));
    }
    if (x.unwatched > 0) {
      nodes.push(el("p", "subtle", "تصاميم بدأت قبل نظام خطوات التكلفة ولم يتابعها أحد منذ عشر دقائق، فحُسبت بميزانية التصميم كاملة حتى تُتابَع أو تنتهي: "
        + count(x.unwatched) + "."));
    }
  }
  for (const watcher of [x && x.watcher, x && x.finisher]) {   // the designs watcher; the finisher (FB-23)
    if (watcher && watcher.message) nodes.push(el("p", "subtle", watcher.message + (watcher.at ? " آخر جولة: " + when(watcher.at) + "." : "")));
  }
  const alerts = (x && x.alerts) || [];
  nodes.push(alerts.length
    ? table(["تنبيه اليوم", "المسار", "الوقت"], alerts.map((a) => [SPEND_ALERT[a.threshold] || String(a.threshold), a.label, when(a.noted_at)]))
    : el("p", "subtle", "لا تنبيهات إنفاق اليوم."));
  const worst = (x && x.worst_request_cents) || {};
  if (worst.quick) {
    nodes.push(el("p", "subtle", "أسوأ تكلفة لطلب واحد للذكاء الاصطناعي، يُرفع بها حجز المهمة قبل كل طلب إذا لزم: التوليد السريع "
      + usd(worst.quick) + "، الاستئناف " + usd(worst.retry) + "، التعديل " + usd(worst.edit) + "، قراءة الوصف " + usd(worst.reading) + "."));
  }
  fill("spend", ...nodes);
}

function renderSettings(s) {
  const limits = s.server_limits || {};
  const scan = {format_only: "فحص بنية الملف فقط", required: "الفحص الخاص إلزامي", unavailable: "الرفع موقوف حتى ضبط الفاحص"};
  const d = s.designer || {}, p = s.photoreal || {};
  fill("settings",
    el("h3", null, "المصمم الذكي"),
    stats([
      [d.limit_scope === "day" ? "حد التصاميم لكل حساب يوميًا" : "حد التصاميم لكل حساب في الفترة التجريبية",
       count(d.per_account ?? d.per_account_daily)],
      ["يُحسب الحد منذ", d.limit_since ? String(d.limit_since).slice(0, 10) : "آخر 24 ساعة"],
      ["السقف اليومي (كل الحسابات)", usd(d.daily_cap_cents)],
      ["ميزانية التصميم الواحد", usd(d.session_budget_cents)],
      ["مفتوح لكل الحسابات («*»)", yes(d.open_to_all)],
      ["حسابات مستثناة من الحدود", count(d.listed_accounts)],
    ]),
    el("h3", null, "الصور الواقعية"),
    stats([
      ["الخدمة مفعّلة", yes(p.configured)],
      ["صور لكل حساب يوميًا", count(p.per_account_daily)],
      ["ألبومات لكل حساب يوميًا", count(p.albums_per_account_daily)],
      ["فيديو لكل حساب يوميًا", count(p.videos_per_account_daily)],
      ["السقف اليومي", dollars(p.daily_cap_usd)],
    ]),
    el("h3", null, "إعدادات الخادم"),
    stats([
      ["سقف الطلبات اليومي في التطبيق", count(limits.daily_requests)],
      ["إرسال تصاميم مكتبة المراجع", limits.library_references == null ? "غير معلوم" : yes(limits.library_references)],
      ["سياسة فحص المخططات", scan[limits.plan_scan] || "غير معلومة"],
    ]),
    el("p", "subtle", "قد يفرض العداد المشترك سقفًا أقل. تعرض هذه القيم الإعدادات فقط، ويحتاج توفر الفاحص إلى اختبار رفع."),
    el("h3", null, "هذه الصفحة"),
    stats([
      ["مفتاح Admin مضبوط", yes(s.admin_key_set)],
      ["حسابات المالك في ACS_ADMIN_USER_IDS", count(s.admin_accounts)],
    ]));
}

function renderAlerts(list) {
  if (!list || !list.length) {
    fill("alerts", el("p", "subtle", "لا تنبيه منذ آخر تشغيل للخادم (آخر 30 يومًا)."));
    return;
  }
  const [last, ...rest] = list;
  const nodes = [notice(last.label + " — " + ago(last.minutes_ago))];
  if (rest.length) {
    const ul = el("ul", "alerts");
    for (const a of rest) ul.append(el("li", null, a.label + " — " + ago(a.minutes_ago)));
    nodes.push(ul);
  }
  nodes.push(el("p", "subtle", "تُحفظ التنبيهات في ذاكرة الخادم، وتضيع عند إعادة تشغيله."));
  fill("alerts", ...nodes);
}

// The owner hears of an alert at once only with the token set (acs_alert_notify).
function renderNotice(n) {
  n = n || {};
  const rows = [["التنبيه الفوري بالإيميل (GitHub)", n.configured ? "مفعّل" : "غير مفعّل"]];
  if (n.state === "sent") rows.push(["آخر تنبيه أُرسل", when(n.at)]);
  if (n.state === "failed") rows.push(["آخر محاولة لم تصل", when(n.at), n.error || ""]);
  const nodes = [stats(rows)];
  if (!n.configured) {
    nodes.push(el("p", "subtle", "لتفعيله: أنشئ في GitHub مفتاحًا من نوع Fine-grained token لهذا المستودع فقط بصلاحية Issues: Read and write، وضعه بنفسك في Render باسم ACS_ALERT_GITHUB_TOKEN. بدونه يصل التنبيه عبر الفحص الآلي، وقد يتأخر حتى 12 ساعة."));
  } else {
    nodes.push(el("p", "subtle", "يفتح الخادم بلاغًا في GitHub فور نفاد رصيد أو بلوغ السقف اليومي، فيصلك إيميل وإشعار في تطبيق GitHub."));
  }
  fill("alertNotice", ...nodes);
  $("alertTest").disabled = !n.configured;
}

async function sendTestAlert() {
  const out = $("alertTestStatus");
  $("alertTest").disabled = true;
  out.replaceChildren(document.createTextNode("جارٍ الإرسال…"));
  try {
    const s = await session();
    if (!s) {
      if (s === null) gate({ text: "انتهت الجلسة. سجّل الدخول من الصفحة الرئيسية ثم ارجع.", link: true });
      return;
    }
    let res;
    try {
      res = await call("/admin/alert-test", { method: "POST", token: s.access_token, body: {} });
    } catch (e) {
      out.textContent = "تعذّر الاتصال بالخادم؛ لم يُرسل التنبيه.";
      return;
    }
    if (res.status === 404) {
      gate({ text: "هذه الصفحة لحساب المالك فقط.", id: s.user.id });
      return;
    }
    if (res.status !== 200) {
      const error = (res.data && res.data.error) || {};
      out.textContent = (error.message || "لم يُرسل التنبيه.") + (error.code ? " (" + error.code + ")" : "");
      return;
    }
    const link = res.data && typeof res.data.link === "string" && res.data.link.startsWith("https://github.com/") ? res.data.link : null;
    out.replaceChildren(document.createTextNode("أُرسل. انظر بريدك أو تطبيق GitHub. "));
    if (link) {
      const a = el("a", null, "افتح البلاغ");
      a.href = link;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      out.append(a);
    }
    await load(false);
  } finally {
    $("alertTest").disabled = false;
  }
}

/* ── the exam of the reading (acs_reading_exam): it spends money, so only his press starts it ── */
let examTimer = null;

function renderExam(x) {
  clearTimeout(examTimer);
  $("exam").hidden = !(x && x.texts);
  if ($("exam").hidden) return;
  const outOf = (a, b) => { const span = el("span"); span.append(num(a), " من ", num(b)); return span; };
  fill("examNow", stats([["قُرئ", outOf(count(x.read), count(x.texts))], ["صُرف", outOf(usd(x.spent_cents), usd(x.ceiling_cents))]]), meter(x.texts - x.waiting, x.texts, "ما أُرسل من الأوصاف"));
  const begun = x.waiting < x.texts;
  $("examStart").hidden = Boolean(x.running || !x.waiting || x.full);
  $("examStart").textContent = (begun ? "أكمل القياس (السقف الكلي " : "ابدأ القياس (بحد أقصى ") + usd(x.ceiling_cents) + ")";
  $("examStop").hidden = !x.running;
  $("examStop").disabled = Boolean(x.stopping);
  $("examStatus").textContent = x.stopping ? "يتوقف بعد الوصف الحالي…"
    : x.running ? "القياس يعمل على الخادم. يمكنك إغلاق الصفحة." : x.message || "";
  if (x.running) examAgain(5000);
}

function examAgain(ms) {
  clearTimeout(examTimer);
  examTimer = setTimeout(() => exam(), ms);
}

async function exam(action) {
  const wait = on => { if (action) $("examStart").disabled = $("examStop").disabled = on; };
  wait(true);
  try {
    const s = await session(action === "start" ? 2700 : undefined);     // it reads for as long as this session lasts
    wait(false);
    if (!s) return;
    wait(true);
    const res = await call("/admin/reading-exam", { token: s.access_token, ...(action ? { method: "POST", body: { action } } : {}) });
    wait(false);
    if (res.status === 200) return renderExam(res.data);
    if (action) $("examStatus").textContent = (res.data && res.data.error && res.data.error.message) || "القياس غير متاح الآن.";
  } catch (e) {
    wait(false);
    if (action) $("examStatus").textContent = "تعذّر الاتصال بالخادم، فلا نعرف هل وصلت ضغطتك. تظهر حال القياس هنا بعد قليل.";
  }
  if (!$("exam").hidden) examAgain(15000);      // one bad answer does not end the watching
}

/* ── the page ────────────────────────────────────────────────────────────── */
function setStatus(text) {
  $("status").textContent = text || "";
  $("status").hidden = !text;
}

function gate({ text, id, link, retry }) {
  $("report").hidden = true;
  $("gate").hidden = false;
  $("gateText").textContent = text || "";
  $("gateIdRow").hidden = !id;
  $("gateHint").hidden = !id;
  $("gateId").textContent = id || "";
  $("gateLinkRow").hidden = !link;
  $("gateRetryRow").hidden = !retry;
  $("refresh").disabled = !!id || !!link;
  setStatus("");
}

function render(data) {
  $("gate").hidden = true;
  $("report").hidden = false;
  const throttled = renderAnthropic(data.anthropic || {});
  renderDesigner(data.designer || {});
  renderPhotoreal(data.photoreal || {});
  renderUsage(data.usage, data.database_error);
  markOurBrowser();
  renderJourney(data.journey, data.database_error);
  renderSpend(data.spend, data.database_error);
  renderSettings(data.settings || {});
  renderAlerts(data.alerts);
  renderNotice(data.alert_notice);
  exam();
  $("generated").textContent = "حُدّثت هذه الصفحة " + when(data.generated_at);
  setStatus("");
  clearTimeout(retryTimer);
  if (throttled && throttled.retry_after_s) {
    retryTimer = setTimeout(() => load(false), Math.min(120, throttled.retry_after_s + 2) * 1000);
  }
}

async function session(least) {
  try {
    return await freshSession(least);
  } catch (e) {
    gate({ text: "تعذّر تجديد الجلسة: لا اتصال بالخادم.", retry: true });
    return undefined;
  }
}

async function load(fresh) {
  if (loading) return;
  loading = true;
  $("refresh").disabled = true;
  setStatus("جارٍ جلب الأرقام…");
  try {
    const s = await session();
    if (s === undefined) return;
    if (!s) {
      gate({ text: "سجّل الدخول من الصفحة الرئيسية أولًا، ثم ارجع إلى هذه الصفحة.", link: true });
      return;
    }
    let res;
    try {
      res = await call("/admin/overview" + (fresh ? "?fresh=1" : ""), { token: s.access_token });
    } catch (e) {
      gate({ text: "تعذّر الاتصال بالخادم. تحقق من الإنترنت ثم أعد المحاولة.", retry: true });
      return;
    }
    if (res.status === 404) {
      gate({ text: "هذه الصفحة لحساب المالك فقط.", id: s.user.id });
      return;
    }
    if (res.status !== 200 || !res.data || typeof res.data !== "object") {
      gate({ text: "لم يكتمل التقرير (" + res.status + "). أعد المحاولة بعد قليل.", retry: true });
      return;
    }
    render(res.data);
  } finally {
    loading = false;
    if ($("gate").hidden) $("refresh").disabled = false;
  }
}

function localInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate())
    + "T" + pad(date.getHours()) + ":" + pad(date.getMinutes());
}

async function saveBalance(event) {
  event.preventDefault();
  const out = $("balanceStatus");
  const amount = $("balanceUsd").value.trim().replace(/[$,\s]/g, "");
  const local = $("balanceAsOf").value;
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(amount)) {
    out.textContent = "اكتب الرصيد بالدولار بأرقام لاتينية، مثل 125.40.";
    return;
  }
  const at = new Date(local);
  if (!local || Number.isNaN(at.getTime())) {
    out.textContent = "اختر وقت قراءة الرصيد.";
    return;
  }
  $("balanceSave").disabled = true;
  out.textContent = "جارٍ الحفظ…";
  try {
    const s = await session();
    if (!s) {
      if (s === null) gate({ text: "انتهت الجلسة. سجّل الدخول من الصفحة الرئيسية ثم ارجع.", link: true });
      return;
    }
    let res;
    try {
      res = await call("/admin/balance", { method: "POST", token: s.access_token,
        body: { balance_usd: amount, as_of: at.toISOString() } });
    } catch (e) {
      out.textContent = "تعذّر الاتصال بالخادم؛ لم يُحفظ الرصيد.";
      return;
    }
    if (res.status === 404) {
      gate({ text: "هذه الصفحة لحساب المالك فقط.", id: s.user.id });
      return;
    }
    if (res.status !== 200) {
      const message = res.data && res.data.error && res.data.error.message;
      out.textContent = (message || "لم يُحفظ الرصيد.") + (res.data && res.data.error && res.data.error.sql ? " " + res.data.error.sql : "");
      return;
    }
    out.textContent = "حُفظ الرصيد.";
    await load(false);
  } finally {
    $("balanceSave").disabled = false;
  }
}

function start() {
  const now = new Date();
  $("balanceAsOf").value = localInputValue(now);
  $("balanceAsOf").max = localInputValue(new Date(now.getTime() + 5 * 60000));
  $("refresh").addEventListener("click", () => load(true));
  $("gateRetry").addEventListener("click", () => load(false));
  $("balanceForm").addEventListener("submit", saveBalance);
  $("alertTest").addEventListener("click", sendTestAlert);
  $("examStart").addEventListener("click", () => exam("start"));
  $("examStop").addEventListener("click", () => exam("stop"));
  load(false);
}

start();
