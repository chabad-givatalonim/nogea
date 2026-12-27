"use strict";
/* מסך הבדיקה. כל שינוי נשלח מיד לשרת המקומי ונשמר; המסך רק מציג את המסמך. */

const $ = (s, root) => (root || document).querySelector(s);
const $$ = (s, root) => [...(root || document).querySelectorAll(s)];
const esc = Stage.esc;
const make = html => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };
const clock = s => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.floor(Math.max(0, s) % 60)).padStart(2, "0")}`;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const wait = ms => new Promise(r => setTimeout(r, ms));
const uid = () => "L" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
/* הגופן חייב להיות טעון לפני שמודדים כתובית */
const fontsReady = Promise.all(["700 80px Rubik", "800 80px Rubik", "900 120px Rubik"].map(f => document.fonts.load(f, "אבג"))).catch(() => { });
const S = { pid: null, data: null, state: null, tab: "cap", editing: false, showAll: false, online: true, up: null };

/* ---------- תקשורת ---------- */
async function call(url, body) {
  let r;
  const text = body === undefined ? "" : JSON.stringify(body);
  try {
    r = await fetch(url, body === undefined ? { cache: "no-store" } : { method: "POST", keepalive: text.length < 20000, headers: { "X-App": "nogea", "Content-Type": "application/json" }, body: text });
  } catch (e) { const x = new Error("אין קשר למערכת"); x.net = true; throw x; }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || "משהו השתבש");
  return j;
}
function send(url, file, onProgress) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest();
    x.open("POST", url);
    x.setRequestHeader("X-App", "nogea");
    x.upload.onprogress = e => onProgress && e.lengthComputable && onProgress(e.loaded / e.total);
    x.onload = () => { let j = {}; try { j = JSON.parse(x.responseText); } catch (e) { } x.status === 200 ? ok(j) : no(new Error(j.error || "ההעלאה נכשלה")); };
    x.onerror = () => no(new Error("ההעלאה נכשלה"));
    x.send(file);
  });
}
let toastT;
function toast(msg, bad, stay) {          // stay: נשאר עד ההודעה הבאה
  const t = $("#toast");
  t.textContent = msg; t.className = "on" + (bad ? " err" : "");
  clearTimeout(toastT); if (!stay) toastT = setTimeout(() => t.className = "", bad ? 5200 : 2400);
}
async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const a = make("<textarea></textarea>"); a.value = text; document.body.append(a); a.select(); document.execCommand("copy"); a.remove(); }
  toast(what || "הועתק");
}

/* ---------- תור השינויים ---------- */
const Q = { list: [], busy: false, t: 0 };
function push(op) {
  const last = Q.list[Q.list.length - 1];
  if (op.op === "text" && last && last.op === "text" && last.id === op.id && !last.sent) last.text = op.text;
  else if (op.op === "texts" && last && last.op === "texts" && last.key === op.key && !last.sent) last.value = op.value;
  else if (op.op === "cover" && "text" in op && last && last.op === "cover" && "text" in last && !last.sent) last.text = op.text;
  else Q.list.push(op);
  saved(false);
  clearTimeout(Q.t);
  Q.t = setTimeout(pump, /^(text|texts)$/.test(op.op) || "text" in op ? 280 : 0);
}
async function pump() {
  if (Q.busy) return;
  Q.busy = true;
  const pid = S.pid;
  let res = null, err = null;
  while (Q.list.length) {
    const op = Q.list[0];
    op.sent = true;
    const { sent, ...body } = op;
    try { res = await call(`/api/p/${pid}/op`, body); Q.list.shift(); }
    catch (e) {
      if (e.net) { offline(true); await wait(900); continue; }
      Q.list.shift(); err = e;
    }
  }
  Q.busy = false;
  if (pid !== S.pid) return;
  if (err) { toast(err.message, true); res = await call(`/api/p/${pid}`).catch(() => null); }
  if (res && !Q.list.length) take(res);
  if (!Q.list.length) saved(true);
}
async function flush() { clearTimeout(Q.t); while (Q.list.length || Q.busy) { pump(); await wait(30); } }
addEventListener("pagehide", () => {
  if (document.activeElement) document.activeElement.blur();          // תיאור או שם שעוד עומד בהם הסמן נכנסים לתור
  const ops = Q.list.filter(o => !o.sent).map(({ sent, ...o }) => o);
  if (ops.length) fetch(`/api/p/${S.pid}/ops`, { method: "POST", keepalive: true, headers: { "X-App": "nogea", "Content-Type": "application/json" }, body: JSON.stringify({ ops }) });
});
function saved(ok) { const s = $("#saved"); if (s) { s.textContent = ok ? "✓ נשמר" : "שומר…"; s.className = "saved" + (ok ? "" : " busy"); } }
function offline(on) {
  if (S.online === !on) return;
  S.online = !on;
  if (on) modal(`<h3>המערכת לא פועלת כרגע</h3><p>כל מה ששמרת נשאר. לחץ שוב לחיצה כפולה על הקיצור <b>נוגע בפרשה</b>, והמסך יתחבר לבד.</p>`, true);
  else closeModal();
}

/* ---------- מעקב אחרי המצב ---------- */
async function poll() {
  try {
    S.state = await call("/api/state");
    offline(false);
    dress(S.state.brand);
    if (!S.pid) home();
    else {
      const b = S.state.projects.find(p => p.id === S.pid);
      const d = S.data && S.data.state;
      if (!b) go("");
      else if (!d || b.status !== d.status || b.ready !== d.ready) await reload();
      else if (S.screen === "wait") progress(b);
      else if (S.screen === "edit") {
        const T = S.data.timeline;
        if (!Q.list.length && !Q.busy && (b.rev !== d.rev || b.pics !== d.pics || b.making !== d.making || b.offline !== d.offline || (b.sig === T.sig && (b.preview !== T.preview || JSON.stringify(b.bed) !== JSON.stringify(T.bed))))) await reload(true);
        else if (S.late && S.tab === "pic") pictures();
      }
    }
  } catch (e) { if (e.net) { S.miss = (S.miss || 0) + 1; if (S.miss > 3) offline(true); } else console.error(e); return; }
  S.miss = 0;
}
(async function loop() { for (;;) { await poll(); await wait(S.pid ? 700 : 1000); } })();

async function reload(soft) {
  const pid = S.pid, r = await call(`/api/p/${pid}`);
  if (pid !== S.pid || (soft && (Q.list.length || Q.busy))) return;
  take(r);
}
/* תשובה לפעולה ארוכה (העלאה, למשל): נכנסת רק אם עדיין נמצאים באותו סרטון, ולא על חשבון הקלדה שעוד לא נשמרה */
function late(pid, r) { if (pid === S.pid && !Q.list.length && !Q.busy) take(r); return pid === S.pid; }
function take(r) {
  const old = S.data && S.data.state;
  S.data = r;
  if (!old || old.status !== r.state.status || old.ready !== r.state.ready || !S.screen || S.screen === "home") show();
  else if (S.screen === "edit") refresh();
}
function go(pid, edit) {
  S.pid = pid || null; S.data = null; S.screen = null; S.editing = !!edit; S.tab = "cap"; S.homeKey = null;
  history.replaceState(null, "", pid ? "#" + pid : "#");
  if (pid) reload().catch(e => { toast(e.message, true); go(""); });
  else if (S.state) home();
}
function show() {
  const s = S.data.state;
  closeModal();
  if (s.status === "error" && !s.ready) return failed(s);
  if (!s.ready || s.status === "rendering" || s.status === "working" || s.status === "queued") return progress(s, true);
  if (s.status === "done" && !S.editing) return finished();
  editor();
}

/* ---------- כותרת ---------- */
const crest = k => `/logo/${k}?v=${S.brand ? S.brand.v : 0}`;
/* הלוגואים והצבעים שהמשתמש בחר, בכל המסכים */
function dress(b) {
  if (!b || S.brand && S.brand.v === b.v) return;
  S.brand = b;
  for (const k in b.css) document.documentElement.style.setProperty(k, b.css[k]);
  $$("#top .logo").forEach(i => i.src = crest("nogea"));
}
function header(html) { $("#top").innerHTML = `<img class="logo" src="${crest("nogea")}" alt="">` + html; }

/* ---------- מסך הבית ---------- */
const CHIP = {
  queued: ["ממתין בתור", ""], working: ["בעבודה", "go"], review: ["מחכה לבדיקה שלך", "go"], rendering: ["מכין סרטון סופי", "go"], done: ["מוכן לפרסום", "ok"], error: ["צריך עזרה", "go"]
};
function home() {
  const st = S.state, P = st.projects;
  const key = JSON.stringify([P.map(p => [p.id, p.name, p.status, p.error, p.dirty, p.ready, p.cover_t, p.warn, p.making]), st.approved, st.settings.mode, st.low]);
  if (S.screen !== "home" || S.homeKey !== key) {
    const first = S.screen !== "home";
    S.screen = "home"; S.homeKey = key;
    if (first) {
      header(`<h1 class="grow">נוגע בפרשה – עורך הסרטונים</h1><button class="btn ghost" data-do="brand">לוגו ופרטים</button><button class="btn ghost" data-do="dict">המילון שלי</button><button class="btn ghost" data-do="notes">הערות לשיפור</button><button class="btn ghost" data-do="settings">הגדרות</button>`);
      $("#main").innerHTML = `<div class="home"><div><div class="warnbar" id="low" hidden></div><button class="drop" id="drop"><b>גרור לכאן צילום מהטלפון</b><span>או לחץ כאן לבחירת קובץ. אפשר גם פשוט להעתיק לתיקייה "${esc(st.raw)}"</span><div class="bar" id="upbar" hidden><i></i></div></button>
        <div class="note"><span id="mode"></span><button class="btn small" data-do="raw">פתח את התיקייה</button></div><div id="list"></div></div></div>`;
      const d = $("#drop");
      d.onclick = () => pick("video/*", true, uploadRaw);
      dropZone(d, uploadRaw);
    }
    const s = st.settings;
    $("#low").hidden = !st.low; $("#low").textContent = `נשארו רק ${st.low} ג'יגה פנויים בדיסק. כדאי לפנות מקום, כדי שהעריכה לא תיעצר באמצע.`;
    $("#mode").textContent = s.mode === "alone" ? "המערכת עובדת לבד. אפשר לפתוח כל סרטון ולתקן." : s.mode === "review" ? "כל סרטון מחכה לבדיקה שלך." :
      st.approved < s.review_first ? `בדיקה לפני כל סרטון: אישרת ${st.approved} מתוך ${s.review_first} הראשונים. אחר כך המערכת עובדת לבד.` : "המערכת עובדת לבד. אפשר לפתוח כל סרטון ולתקן.";
    $("#list").innerHTML = P.length ? P.map(card).join("") : `<div class="steps"><div><b>1</b>שמים צילום</div><div><b>2</b>בודקים עד 5 דקות</div><div><b>3</b>מפרסמים</div></div>`;
  }
  for (const p of P) {
    const c = $(`#list [data-id="${p.id}"]`);
    if (!c) continue;
    const bar = $(".bar i", c), txt = $(".st", c);
    if (bar) bar.style.width = Math.round((p.progress || 0) * 100) + "%";
    if (txt) txt.textContent = p.status === "queued" ? "ממתין בתור" : `${p.stage || "עובד"} · ${Math.round((p.progress || 0) * 100)}%${left(p)}`;
  }
}
const left = p => p.left == null ? "" : p.left > 95 ? ` · נשארו בערך ${Math.round(p.left / 60)} דקות` : p.left > 40 ? " · נשארה בערך דקה" : " · עוד רגע";
function card(p) {
  const [t, c] = CHIP[p.status] || ["", ""];
  const run = p.status === "working" || p.status === "rendering" || p.status === "queued";
  const th = p.ready ? `style="background-image:url('/m/${p.id}/frame?t=${p.cover_t || 1}&w=270')"` : "";
  const acts = p.status === "review" ? `<button class="btn main" data-do="open">לבדיקה</button>`
    : p.status === "done" ? `<button class="btn navy" data-do="open">צפייה</button><button class="btn small" data-do="folder">פתח תיקייה</button>`
      : p.status === "error" ? `<button class="btn navy" data-do="retry">נסה שוב</button>${p.ready ? `<button class="btn small" data-do="edit">לעריכה</button>` : ""}` : "";
  return `<div class="vid" data-id="${p.id}"><div class="th" ${th}></div><div class="in"><h2>${esc(p.name)}</h2>
    ${run ? `<p class="st"></p><div class="bar"><i></i></div>` : `<span class="chip ${c}">${t}</span>${p.status === "error" ? `<p class="err">${esc(p.error || "")}</p>` : ""}${p.dirty ? ` <span class="chip go">יש שינויים שעוד לא בסרטון</span>` : ""}${p.warn && p.status === "done" ? ` <span class="chip go">כדאי להציץ: ${esc(p.warn)}</span>` : ""}${p.making ? ` <span class="chip"><i class="spin"></i>${p.making === 1 ? "מכין תמונה" : `מכין ${p.making} תמונות`}</span>` : ""}`}
    </div><div class="acts">${acts}<button class="btn small ghost" data-do="hide" title="הקבצים שלך לא נמחקים">הסר מהרשימה</button></div></div>`;
}
async function uploadRaw(files) {
  const bar = $("#upbar");
  for (const f of files) {
    if (bar) { bar.hidden = false; }
    try { await send(`/api/upload?name=${encodeURIComponent(f.name)}`, f, x => bar && ($("i", bar).style.width = x * 100 + "%")); toast("התקבל. מתחיל לעבוד."); }
    catch (e) { toast(e.message, true); }
  }
  if (bar) { bar.hidden = true; }
}
function pick(accept, many, fn) {
  const i = make(`<input type="file" accept="${accept}" ${many ? "multiple" : ""} hidden>`);
  document.body.append(i);
  i.onchange = () => { if (i.files.length) fn([...i.files]); i.remove(); };
  i.click();
}
function dropZone(d, fn) {
  let n = 0;
  d.addEventListener("dragenter", e => { e.preventDefault(); e.stopPropagation(); n++; d.classList.add("over"); });
  d.addEventListener("dragleave", e => { e.stopPropagation(); if (--n <= 0) { n = 0; d.classList.remove("over"); } });
  d.addEventListener("dragover", e => { e.preventDefault(); e.stopPropagation(); });
  d.addEventListener("drop", e => { e.preventDefault(); e.stopPropagation(); n = 0; d.classList.remove("over"); const f = [...e.dataTransfer.files]; if (f.length) fn(f); });
}
addEventListener("dragover", e => e.preventDefault());
addEventListener("drop", e => e.preventDefault());

/* ---------- המתנה, שגיאה, סיום ---------- */
function progress(s, fresh) {
  if (fresh || S.screen !== "wait") {
    S.screen = "wait";
    header(`<h1 class="grow">${esc(s.name)}</h1><button class="btn" data-do="home">לכל הסרטונים</button>`);
    $("#main").innerHTML = `<div class="center"><h2 id="pt"></h2><div class="bar"><i id="pb"></i></div><p id="pp"></p><p class="note">אפשר להמשיך לעבוד במחשב. המערכת ממשיכה גם אם סוגרים את החלון.</p></div>`;
  }
  $("#pt").textContent = s.status === "queued" ? "ממתין בתור" : s.stage || "עובד";
  $("#pb").style.width = Math.round((s.progress || 0) * 100) + "%";
  $("#pp").textContent = Math.round((s.progress || 0) * 100) + "%" + left(s);
}
function failed(s) {
  S.screen = "failed";
  header(`<h1 class="grow">${esc(s.name)}</h1><button class="btn" data-do="home">לכל הסרטונים</button>`);
  $("#main").innerHTML = `<div class="center"><h2>לא הצלחתי לסיים</h2><p>${esc(s.error || "")}</p><button class="btn main" data-do="retry">נסה שוב</button></div>`;
}
function finished() {
  S.screen = "done";
  const s = S.data.state, t = S.data.doc.texts, c = s.check || {};
  call(`/api/p/${S.pid}/seen`, {}).catch(() => { });
  header(`<h1 class="grow">${esc(s.name)}</h1><button class="btn" data-do="home">לכל הסרטונים</button>`);
  $("#main").innerHTML = `<div class="done"><video controls preload="metadata" src="/out/${S.pid}/video?r=${s.rendered || 0}" poster="/out/${S.pid}/cover?r=${s.rendered || 0}"></video><div class="r">
    <h2>${s.dirty ? "יש שינויים שעוד לא בסרטון" : "מוכן לפרסום"}</h2><p>${c.duration ? `${Math.round(c.duration)} שניות · ${c.mb} מ"ב · מתאים לאינסטגרם, טיקטוק, פייסבוק, שורטס ווואטסאפ` : ""}</p>
    ${s.old_look && !s.dirty ? `<p class="say2">הלוגו או הצבעים השתנו אחרי שהסרטון הזה הוכן. <button class="btn small" data-do="approve">הכן שוב עם החדשים</button></p>` : ""}
    <div class="btns"><button class="btn main" data-do="${s.dirty ? "approve" : "folder"}">${s.dirty ? "הכן את הסרטון מחדש" : "פתח את התיקייה עם הסרטון"}</button>
    <button class="btn" data-copy="instagram">העתק תיאור לאינסטגרם ולפייסבוק</button><button class="btn" data-copy="tiktok">העתק תיאור לטיקטוק</button>
    <button class="btn" data-copy="youtube">העתק כותרת ליוטיוב שורטס</button><button class="btn" data-copy="whatsapp">העתק הודעה לוואטסאפ</button>
    <button class="btn" data-do="edit">רוצה לתקן משהו</button></div></div></div>`;
  $$("[data-copy]").forEach(b => b.onclick = () => copy(t[b.dataset.copy] || ""));
}

/* ---------- עורך ---------- */
let rows = new Map(), raf = 0, V = null;
const line = id => S.data.doc.lines.find(l => l.id === id);
const kept = () => S.data.doc.lines.filter(l => !l.cut);          // גם משפט שהכתובית שלו נמחקה: הוא עדיין נשמע בסרטון
const live = () => kept().filter(l => l.words.length);
const moment = id => S.data.doc.broll.find(m => m.id === id);
const textOf = l => l.words.map(w => w.t).join(" ");

function editor() {
  S.screen = "edit"; rows = new Map(); S.pv = null; S.capKey = null; S.nowId = null;
  const s = S.data.state;
  header(`<input class="name grow" id="name" value="${esc(s.name)}" title="שם הסרטון" spellcheck="false"><span id="saved" class="saved">✓ נשמר</span>
    <button class="icon" data-do="undo" title="ביטול פעולה (Ctrl+Z)">↶</button><button class="icon" data-do="redo" title="החזרת פעולה">↷</button>
    <button class="btn ghost" data-do="notes">הערה לשיפור</button><button class="btn" data-do="home">לכל הסרטונים</button><button class="btn main" data-do="approve">מאשר, להכין סרטון</button>`);
  $("#name").onchange = e => call(`/api/p/${S.pid}/rename`, { name: e.target.value }).then(r => { S.data.state.name = r.state.name; e.target.value = r.state.name; saved(true); }).catch(x => toast(x.message, true));
  $("#name").onkeydown = e => { if (e.key === "Enter") e.target.blur(); };
  $("#main").innerHTML = `<div class="edit"><section class="work"><div class="warnbar" id="errbar" hidden><span class="grow"></span><button class="btn small" data-do="${s.failed === "process" ? "retry" : "approve"}">נסה שוב</button></div><div class="tabs" role="tablist">
      <button data-tab="cap">1. כתוביות<em id="n-cap"></em></button><button data-tab="pic">2. תמונות<em id="n-pic"></em></button><button data-tab="mus">3. מנגינה</button><button data-tab="cov">4. שער ותיאור</button></div>
      <div class="pane" id="p-cap"></div><div class="pane" id="p-pic" hidden></div><div class="pane" id="p-mus" hidden></div><div class="pane" id="p-cov" hidden></div></section>
    <section class="side"><div class="phone" id="phone"><video class="base" id="vid" playsinline preload="auto"></video>
      <div class="stage" id="stage"><img class="roll" id="rimg" alt=""><video class="roll" id="rvid" muted playsinline preload="auto"></video><div id="corner"></div><div class="cap-box" id="capbox"></div><div id="ecard"></div><div id="elogo"></div></div>
      <div class="big" id="big">▶</div><div class="wait" id="pvwait" hidden></div><div class="upd" id="upd" hidden>מעדכן תצוגה…</div></div>
      <div class="ctl"><button id="play" title="נגן / עצור (רווח)">▶</button><input type="range" id="seek" min="0" max="1" step="0.01" value="0"><span id="time"></span></div>
      <p class="tip">לחיצה על מילה בסרטון מדגישה אותה בזהב</p><audio id="bed" preload="auto"></audio><audio id="tune"></audio></section></div>`;
  $$("[data-tab]").forEach(b => b.onclick = () => tab(b.dataset.tab));
  V = $("#vid");
  const phone = $("#phone"), stage = $("#stage");
  new ResizeObserver(() => { stage.style.transform = `scale(${phone.clientWidth / 1080})`; }).observe(phone);
  closing();
  phone.onclick = e => { const w = e.target.closest(".cap .w"); if (w && S.capId) { V.pause(); toggleWord(S.capId, +w.dataset.k); } else playPause(); };
  $("#play").onclick = playPause;
  $("#seek").oninput = e => { V.currentTime = +e.target.value; draw(); };
  V.onplay = V.onpause = () => { $("#play").textContent = V.paused ? "▶" : "❚❚"; $("#big").hidden = !V.paused || V.currentTime > 0.05; if (!V.paused) { hush(); spin(); } draw(); };
  $("#tune").onended = hush; $("#tune").onerror = () => setTimeout(() => { if ($("#tune").error) hush(); }, 60); $("#bed").onloadeddata = () => draw(); M.now = M.waving = ""; S.hear = false;
  V.onseeked = V.onloadeddata = V.ontimeupdate = () => draw();
  V.onended = () => { V.currentTime = 0; };
  $("#rvid").onseeked = $("#rvid").onloadeddata = () => { if (V.paused) draw(); };
  captionsPane();
  refresh();
  tab(S.tab);
  fontsReady.then(() => { S.capKey = null; draw(); });
}
function tab(t) {
  S.tab = t;
  $$("[data-tab]").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
  for (const k of ["cap", "pic", "mus", "cov"]) $("#p-" + k).hidden = k !== t;
  if (t === "pic") pictures();
  if (t === "mus") musicPane(); else hush();
  if (t === "cov") coverPane();
}
function refresh() {
  const D = S.data, bar = $("#errbar");
  loadPreview(); loadBed();
  bar.hidden = D.state.status !== "error"; $("span", bar).textContent = `הסרטון לא הוכן. ${D.state.error || ""}`;
  const side = D.doc.side || "right";
  $("#corner").innerHTML = S.brand.corner ? Stage.corner(side, crest("nogea")) : "";
  $("#ecard").innerHTML = Stage.endcard(side, crest("chabad"));
  $('[data-do="undo"]').disabled = !D.undo; $('[data-do="redo"]').disabled = !D.redo;
  renderRows();
  counts();
  if (S.tab === "pic") pictures();
  if (S.tab === "mus") musicPane(true);
  if (S.tab === "cov") coverPane(true);
  S.capKey = null;
  // הסמן בכתובית מסוימת: גם התצוגה עומדת עליה (למשל מיד אחרי Enter)
  const row = document.activeElement.closest && document.activeElement.closest("#rows .row");
  if (row && V.paused && S.pv && S.pv.sig === D.timeline.sig && capAt(D.timeline, V.currentTime) !== row.dataset.id) playFrom(row.dataset.id, true);
  draw();
}
function counts() {
  const auto = S.data.pics && S.data.pics.on, n = toCheck().length, m = auto ? unseen().length : S.data.doc.broll.filter(x => !x.file).length;
  $("#n-cap").textContent = n || ""; $("#n-cap").hidden = !n; $("#n-cap").title = "מקומות שכדאי לבדוק";
  $("#n-pic").textContent = m || ""; $("#n-pic").hidden = !m; $("#n-pic").title = auto ? "תמונות חדשות שעוד לא אישרת" : "רגעים שאפשר להוסיף להם תמונה";
}
/* תמונות שהמערכת יצרה, נמצאות בסרטון, ועוד לא אושרו */
const fileOf = m => m && m.file && S.data.files[m.file];
const unseen = () => S.data.timeline.broll.map(b => moment(b.id)).filter(m => { const f = fileOf(m); return f && f.ai && !f.ok; });
const isSus = w => w.sus && !w.ok && !w.u;
function toCheck() { return live().filter(l => l.doubt || l.words.some(isSus)); }

/* ---------- נגן התצוגה ---------- */
function loadPreview() {
  const T = S.data.timeline;
  if (T.preview && (!S.pv || S.pv.sig !== T.sig)) {
    const keep = S.pv && S.capId, off = S.pv ? V.currentTime - ((S.pv.cap[S.capId] || [V.currentTime])[0]) : 0, at = V.currentTime, playing = S.pv && !V.paused;
    S.pv = T;
    V.src = `/m/${S.pid}/${T.preview}`;
    const c = keep && T.cap[keep];
    V.currentTime = clamp(c ? c[0] + Math.max(0, off) : at, 0, T.total);
    if (playing) V.play().catch(() => { });
  }
  const seek = $("#seek"), P = S.pv || T;
  seek.max = P.total;
  $("#upd").hidden = !S.pv || S.pv.sig === T.sig;
  const w = $("#pvwait");
  w.hidden = !!S.pv;
  if (!S.pv) w.textContent = live().length ? "מכין תצוגה…" : "כל הכתוביות הוצאו";
}
const track = () => S.pv && S.pv.sig !== S.data.timeline.sig ? S.pv : S.data.timeline;
function capAt(T, t) {
  let best = null;
  for (const id in T.cap) if (t >= T.cap[id][0] - 1e-3 && t < T.cap[id][1]) best = id;
  return best;
}
function draw() {
  if (S.screen !== "edit" || !S.data || !$("#capbox")) return;
  const T = track(), t = V.currentTime, id = capAt(T, t), l = id && line(id), stale = T !== S.data.timeline;
  if (stale && l && l.cut && !V.paused) { V.currentTime = T.cap[id][1] + 0.01; return; }
  const show = l && !l.cut && t < T.total ? l.words : null;
  const key = show ? id + JSON.stringify(show.map(w => [w.t, w.h, w.g])) : "";
  if (key !== S.capKey) { S.capKey = key; S.capId = show ? id : null; Stage.caption($("#capbox"), show); }
  ending(t, T);
  roll(t, T);
  bedSync();
  if (V.paused) $("#big").hidden = !S.pv || t > 0.05;
  const sk = $("#seek");
  if (document.activeElement !== sk || !V.paused) sk.value = t;
  $("#time").textContent = `${clock(t)} / ${clock(T.total)}`;
  if (S.nowId !== S.capId) {
    const a = rows.get(S.nowId), b = rows.get(S.capId);
    if (a) a.classList.remove("now");
    if (b) { b.classList.add("now"); if (!V.paused && document.activeElement.tagName !== "TEXTAREA") b.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    S.nowId = S.capId;
  }
}
function spin() { cancelAnimationFrame(raf); const f = () => { draw(); if (V && !V.paused) raf = requestAnimationFrame(f); }; raf = requestAnimationFrame(f); }
function playPause() { if (!S.pv) return; V.paused ? V.play().catch(() => { }) : V.pause(); }
function playFrom(id, stay) {
  const c = (track().cap || {})[id];
  if (!c || !S.pv) return;
  V.currentTime = c[0] + 0.02;
  if (!stay) V.play().catch(() => { });
  draw();
}
/* הסיום: יחד עם המילים האחרונות הלוגו המונפש נבנה מתחת לכתובית, וסמל חב"ד מחליף את הלוגו שבפינה */
function closing() {
  const still = Stage.endlogo(crest("disc"), "");
  $("#elogo").innerHTML = S.brand.anim ? Stage.endlogo("", crest("anim")) : still;
  const v = $("#elogo video");
  if (!v) return;
  v.onerror = () => { $("#elogo").innerHTML = still; draw(); };
  v.onseeked = v.onloadeddata = () => { if (V && V.paused) draw(); };
}
function ending(t, T) {
  const d = t - T.logos, on = d >= -0.001, u = clamp(d / 0.3, 0, 1), v = $("#elogo video"), box = $("#elogo .endlogo");
  $("#corner").style.opacity = clamp(1 - d / 0.2, 0, 1);
  $("#ecard").style.opacity = on ? clamp(d / 0.25, 0, 1) : 0;
  box.style.opacity = on ? Math.min(1, u * 1.6) : 0;
  box.style.transform = `scale(${0.82 + 0.18 * (1 - (1 - u) ** 3)})`;
  if (!v) return;
  if (!on || !v.duration) { if (!v.paused) v.pause(); if (v.currentTime && !v.seeking) v.currentTime = 0; return; }
  const sp = Math.max(1, T.anim.touch / Math.max(0.8, T.total - T.logos - 0.5)), [a0, a1] = T.anim.skip, p = d * sp;
  const want = Math.min(p > a0 ? p - a0 + a1 : p, v.duration - 0.05);
  v.playbackRate = sp;
  if (Math.abs(v.currentTime - want) > (V.paused ? 0.04 : 0.25) && !v.seeking) v.currentTime = want;
  if (V.paused !== v.paused) V.paused ? v.pause() : v.play().catch(() => { });
}
/* התמונה המשלימה: אותה תנועה בדיוק כמו בסרטון הסופי */
function place(el, w, h, focus, z, pan) {
  const s = Math.max(1080 / w, 1920 / h) * z, vw = 1080 / (w * s), vh = 1920 / (h * s);
  const l = clamp(focus[0] + pan - vw / 2, 0, 1 - vw), t = clamp(focus[1] - vh / 2, 0, 1 - vh);
  el.style.cssText = `display:block;object-fit:fill;width:${w * s}px;height:${h * s}px;inset:auto;left:${-l * w * s}px;top:${-t * h * s}px`;
}
function roll(t, T) {
  const F = S.data.files, on = T.broll.filter(b => { const m = moment(b.id); return m && m.file && F[m.file]; });
  const k = on.findIndex(b => t >= b.s && t < b.e && t < T.total), im = $("#rimg"), vd = $("#rvid");
  if (k < 0) { im.style.display = "none"; vd.style.display = "none"; if (!vd.paused) vd.pause(); return; }
  const b = on[k], m = moment(b.id), f = F[m.file], focus = m.focus || [0.5, 0.45], url = `/m/${S.pid}/media/${f.view}`;
  if (f.kind === "image") {
    vd.style.display = "none";
    if (im.dataset.u !== url) { im.dataset.u = url; im.src = url; }
    const u = clamp((t - b.s) / Math.max(0.1, b.e - b.s), 0, 1), s = Math.max(1080 / f.w, 1920 / f.h), slack = Math.max(0, f.w * s / 1080 - 1), flip = k % 2;
    place(im, f.w, f.h, focus, 1 + 0.075 * (flip && slack < 0.05 ? 1 - u : u), Math.min(0.10, 0.22 * slack) * (u - 0.5) * (flip ? -1 : 1));
  } else {
    im.style.display = "none";
    if (vd.dataset.u !== url) { vd.dataset.u = url; vd.src = url; }
    place(vd, f.w, f.h, focus, 1, 0);
    const sp = Math.min(1, Math.max(0.55, (f.dur - 0.05) / (b.e - b.s))), want = Math.min((t - b.s) * sp, f.dur - 0.05);
    vd.playbackRate = sp;
    if (Math.abs(vd.currentTime - want) > (V.paused ? 0.04 : 0.3) && !vd.seeking) vd.currentTime = want;
    if (V.paused !== vd.paused) V.paused ? vd.pause() : vd.play().catch(() => { });
  }
}

/* ---------- לשונית הכתוביות ---------- */
function captionsPane() {
  $("#p-cap").innerHTML = `<p class="help"><span><kbd>Enter</kbd> כתובית חדשה</span><span><kbd>Backspace</kbd> בתחילת שורה: חיבור לקודמת</span><span>לחיצה על הזמן: לשמוע</span><button class="btn small ghost" id="all"></button></p><div id="rows"></div>`;
  $("#all").onclick = () => { S.showAll = !S.showAll; renderRows(); };
}
const WHY = { filler: "היסוס", retake: "טייק כפול", stutter: "גמגום", abandoned: "משפט שלא הושלם", selftalk: "הערה לעצמך", quiet: "דיבור חלש ברקע", user: "הוצאת מהסרטון" };
const shown = l => S.showAll || l.why === "user" || l.words.length >= 3;

function renderRows() {
  const box = $("#rows"), L = S.data.doc.lines, want = [];
  if (!box) return;
  for (const l of L) if (!l.cut || shown(l)) want.push([l.cut ? "c" + l.id : l.id, l]);
  const keys = new Set(want.map(w => w[0]));
  let lost = null, before = null;
  for (const [k, n] of rows) {
    if (keys.has(k)) continue;
    if (n.contains(document.activeElement)) { lost = true; before = n.previousElementSibling; while (before && !before.matches(".row")) before = before.previousElementSibling; }
    n.remove(); rows.delete(k);
  }
  let at = box.firstElementChild;
  for (const [k, l] of want) {
    let n = rows.get(k);
    if (!n) { n = l.cut ? goneRow(l) : capRow(l); rows.set(k, n); }
    if (n === at) at = at.nextElementSibling; else box.insertBefore(n, at);
    if (l.cut) $("s", n).textContent = textOf(l); else updateRow(n, l);
  }
  if (lost && before && keys.has(before.dataset.id)) setTimeout(() => { if (document.activeElement === document.body) focusRow(before.dataset.id, "end"); }, 0);
  const auto = L.filter(l => l.cut && l.why !== "user").length, hidden = L.filter(l => l.cut && !shown(l)).length, b = $("#all");
  b.hidden = !auto || (!hidden && !S.showAll);
  b.textContent = S.showAll ? "הסתר גמגומים קטנים" : hidden === 1 ? "הצג גם גמגום קטן אחד שהוצאתי" : `הצג גם ${hidden} גמגומים קטנים שהוצאתי`;
}
function goneRow(l) {
  const n = make(`<div class="gone"><b>✂ ${WHY[l.why] || "הוצא"}</b><s></s><button>החזר לסרטון</button></div>`);
  $("button", n).onclick = () => { const x = line(l.id); x.cut = false; push({ op: "cut", id: l.id, on: false }); renderRows(); };
  return n;
}
function capRow(l) {
  const id = l.id;
  const n = make(`<div class="row" data-id="${id}"><button class="play" title="לשמוע מכאן"></button><div class="field"><div class="ed"><div class="bk" aria-hidden="true"></div><textarea rows="1" spellcheck="false" aria-label="כתובית" placeholder="בלי כתובית. אפשר לכתוב כאן"></textarea></div><div class="hint" hidden></div></div>
    <button class="star" title="הדגשת המילה שבסמן">★</button><button class="x" title="להוציא את המשפט מהסרטון">✂ הוצא</button></div>`);
  const ta = n.ta = $("textarea", n);
  n.bk = $(".bk", n); n.hint = $(".hint", n); n.time = $(".play", n);
  ta.value = textOf(l);
  n.time.onclick = () => { ta.blur(); playFrom(id); };
  ta.oninput = () => typed(n, id);
  ta.onkeydown = e => keys(e, ta, id);
  ta.onfocus = () => { if (S.quiet) return; if (!V.paused) V.pause(); if (S.capId !== id) playFrom(id, true); };
  ta.onclick = ta.onkeyup = () => starState(n, id);
  ta.onblur = () => { const x = S.data && line(id); if (x && !Q.list.length && !Q.busy) ta.value = textOf(x), paint(n, x); };
  const star = $(".star", n);
  star.onmousedown = e => e.preventDefault();
  star.onclick = () => { const k = wordAt(ta); if (k >= 0) { toggleWord(id, k); starState(n, id); } };
  $(".x", n).onclick = () => { const x = line(id); x.cut = true; x.why = "user"; push({ op: "cut", id, on: true }); renderRows(); toast("הוצא מהסרטון. אפשר להחזיר."); };
  return n;
}
function updateRow(n, l) {
  const ta = n.ta, now = textOf(l), c = S.data.timeline.cap[l.id];
  if (ta.value.trim().split(/\s+/).join(" ") !== now) {
    const p = ta.selectionStart;
    ta.value = now;
    if (document.activeElement === ta) ta.setSelectionRange(Math.min(p, now.length), Math.min(p, now.length));
  }
  n.time.textContent = c ? "▶ " + clock(c[0]) : "▶";
  paint(n, l);
  hints(n, l);
}
/* התאמת המילים המוקלדות למילים השמורות, כדי לשמור הדגשות וסימונים בזמן הקלדה */
function match(toks, words) {
  const out = new Array(toks.length).fill(null), n = toks.length, m = words.length;
  if (n === m) return toks.map((t, i) => words[i]);
  let a = 0, b = 0;
  while (a < n && a < m && toks[a] === words[a].t) { out[a] = words[a]; a++; }
  while (b < n - a && b < m - a && toks[n - 1 - b] === words[m - 1 - b].t) { out[n - 1 - b] = words[m - 1 - b]; b++; }
  return out;
}
const tokens = s => s.split(/\s+/).filter(Boolean);
const letters = s => s.replace(/[^\p{L}\p{N}]/gu, "");          // שינוי פיסוק בלבד הוא לא תיקון של המילה
function paint(n, l) {
  const parts = n.ta.value.split(/(\s+)/).filter(Boolean), M = match(tokens(n.ta.value), l.words);
  let i = 0;
  n.bk.innerHTML = parts.map(p => { if (/^\s+$/.test(p)) return esc(p); const w = M[i++] || {}; const c = (w.h ? "h " : "") + (isSus(w) && w.t === p ? "s" : ""); return c.trim() ? `<span class="${c}">${esc(p)}</span>` : esc(p); }).join("") + "\u200b";
}
function typed(n, id) {
  const l = line(id), ta = n.ta;
  if (/\n/.test(ta.value)) { const p = ta.selectionStart; ta.value = ta.value.replace(/\s*\n\s*/g, " "); ta.setSelectionRange(p, p); }
  const T = tokens(ta.value), M = match(T, l.words);
  l.words = T.map((t, i) => { const w = M[i]; return w ? (w.t === t ? w : letters(w.t) === letters(t) ? { ...w, t } : { ...w, t, u: 1, h: w.h || w.hs ? 1 : 0, hs: 0 }) : { t, h: 0, g: 0, u: 1 }; });
  paint(n, l); hints(n, l); counts();
  push({ op: "text", id, text: ta.value });
  S.capKey = null; draw();
}
function neighbour(id, d) { const L = kept(), i = L.findIndex(l => l.id === id); return i < 0 ? null : L[i + d]; }
function focusRow(id, pos) {
  const n = rows.get(id);
  if (!n) return;
  S.quiet = true; n.ta.focus({ preventScroll: true }); S.quiet = false;
  const p = pos === "end" ? n.ta.value.length : Math.min(pos || 0, n.ta.value.length);
  n.ta.setSelectionRange(p, p);
  n.scrollIntoView({ block: "nearest" });
  if (V.paused && S.capId !== id) playFrom(id, true);
}
function keys(e, ta, id) {
  const p = ta.selectionStart, q = ta.selectionEnd, v = ta.value, k = e.key;
  if (e.isComposing) return;
  if ((e.ctrlKey || e.metaKey) && (e.code === "KeyZ" || e.code === "KeyY")) { e.preventDefault(); e.stopPropagation(); push({ op: e.code === "KeyY" || e.shiftKey ? "redo" : "undo" }); return; }
  if (k === "Enter") {
    e.preventDefault();
    const before = v.slice(0, p), after = v.slice(q);
    if (!before.trim()) return;
    if (!after.trim()) { const x = neighbour(id, 1); if (x) focusRow(x.id, 0); return; }
    const l = line(id), nid = uid(), T1 = tokens(before), T2 = tokens(after), M = match([...T1, ...T2], l.words);
    const ws = [...T1, ...T2].map((t, i) => ({ g: 0, h: 0, ...(M[i] || {}), t }));
    const nw = { ...l, id: nid, words: ws.slice(T1.length), doubt: undefined };
    l.words = ws.slice(0, T1.length);
    S.data.doc.lines.splice(S.data.doc.lines.indexOf(l) + 1, 0, nw);
    ta.value = textOf(l);
    push({ op: "split", id, before, after, nid });
    renderRows(); focusRow(nid, 0); S.capKey = null; draw();
  } else if (k === "Backspace" && p === 0 && q === 0) {
    const x = neighbour(id, -1);
    if (!x) return;
    e.preventDefault(); join(x, line(id));
  } else if (k === "Delete" && p === v.length && q === p) {
    const x = neighbour(id, 1);
    if (!x) return;
    e.preventDefault(); join(line(id), x);
  } else if (k === "ArrowUp" && firstRow(ta)) { const x = neighbour(id, -1); if (x) { e.preventDefault(); focusRow(x.id, Math.min(p, textOf(x).length)); } }
  else if (k === "ArrowDown" && lastRow(ta)) { const x = neighbour(id, 1); if (x) { e.preventDefault(); focusRow(x.id, Math.min(p, textOf(x).length)); } }
  else if (k === "Escape") { ta.blur(); }
}
function join(a, b) {
  const n = rows.get(a.id), at = textOf(a).length + (a.words.length ? 1 : 0);
  a.words = [...a.words, ...b.words];
  S.data.doc.lines.splice(S.data.doc.lines.indexOf(b), 1);
  if (n) n.ta.value = textOf(a);
  push({ op: "merge", id: b.id });
  renderRows(); focusRow(a.id, at); S.capKey = null; draw();
}
const oneLine = ta => ta.clientHeight < 60;
const firstRow = ta => oneLine(ta) || ta.selectionStart < ta.value.length * 0.4;
const lastRow = ta => oneLine(ta) || ta.selectionEnd > ta.value.length * 0.6;
function wordAt(ta) {
  const p = ta.selectionStart, T = tokens(ta.value);
  if (!T.length) return -1;
  const k = tokens(ta.value.slice(0, p)).length, inside = p > 0 && /\S/.test(ta.value[p - 1] || "");
  return clamp(inside ? k - 1 : k, 0, T.length - 1);
}
function starState(n, id) { const l = line(id), k = wordAt(n.ta); $(".star", n).classList.toggle("on", !!(l && l.words[k] && l.words[k].h)); }
function toggleWord(id, k) {
  const l = line(id), w = l && l.words[k];
  if (!w) return;
  w.h = w.h ? 0 : 1; w.hs = 0;
  push({ op: "hl", id, k, on: !!w.h });
  const n = rows.get(id);
  if (n) paint(n, l);
  S.capKey = null; draw();
}
function replaceWord(id, k, t) {
  const l = line(id), n = rows.get(id);
  l.words[k] = { ...l.words[k], t, u: 1, raw: undefined, h: l.words[k].h || l.words[k].hs ? 1 : 0, hs: 0 };
  n.ta.value = textOf(l);
  push({ op: "text", id, text: n.ta.value });
  paint(n, l); hints(n, l); counts(); S.capKey = null; draw();
}
/* שורת עזר מתחת לכתובית: מילה שלא הייתי בטוח בה, מילה שתיקנתי לפי המילון, או משפט בספק */
function hints(n, l) {
  const h = [];
  if (l.doubt) h.push(`<span>${esc(l.doubt)}</span><button data-h="keep">להשאיר</button><button data-h="cut">להוציא</button>`);
  l.words.forEach((w, k) => {
    if (h.length > 2) return;
    if (isSus(w)) {
      const alts = (w.alts || []).filter(q => q !== w.t);
      h.push(`<span>לבדוק: <b>${esc(w.t)}</b>${w.raw ? ` (נשמע ”${esc(w.raw.replace(/[.,?!]+$/, ""))}“)` : ""}</span><button data-h="hear" data-k="${k}">▶ לשמוע</button><button data-h="ok" data-k="${k}">נכון</button>${alts.map((q, i) => `<button data-h="alt" data-k="${k}" data-i="${i}">${i ? "או ל־" : "להחליף ל־"}${esc(q)}</button>`).join("")}`);
    } else if (w.raw && !w.u && !w.ok) h.push(`<span>תיקנתי לפי המילון שלך: ${esc(w.raw)} ← <b>${esc(w.t)}</b></span><button data-h="raw" data-k="${k}">לבטל</button>`);
  });
  const html = h.join("");
  if (n.hintKey === html) return;
  n.hintKey = html; n.hint.innerHTML = html; n.hint.hidden = !html;
  $$("button", n.hint).forEach(b => b.onclick = () => {
    const x = line(l.id), k = +b.dataset.k, w = x.words[k];
    switch (b.dataset.h) {
      case "keep": delete x.doubt; push({ op: "keep", id: l.id }); break;
      case "cut": x.cut = true; x.why = "user"; push({ op: "cut", id: l.id, on: true }); renderRows(); return;
      case "ok": w.ok = 1; if (w.hs) { w.h = 1; w.hs = 0; } push({ op: "ok", id: l.id, k }); break;
      case "alt": return replaceWord(l.id, k, w.alts.filter(q => q !== w.t)[+b.dataset.i]);
      case "raw": return replaceWord(l.id, k, w.raw);
      case "hear": return hear(x, k);
    }
    paint(n, x); hints(n, x); counts(); draw();
  });
}
let hearT;
function hear(l, k) {
  const T = track(), c = T.cap[l.id];
  if (!c || !S.pv) return;
  const w = l.words[k], t = c[0] + 0.06 + Math.max(0, (w.a || l.a) - l.a);
  V.currentTime = Math.max(0, t - 0.7);
  V.play().catch(() => { });
  clearTimeout(hearT);
  hearT = setTimeout(() => V.pause(), 1000 * (0.7 + ((w.b || w.a + 0.5) - w.a) + 0.9));
}
document.addEventListener("keydown", e => {
  if (S.screen !== "edit") return;
  const typing = /^(TEXTAREA|INPUT)$/.test(document.activeElement.tagName) && document.activeElement.type !== "range";
  if ((e.ctrlKey || e.metaKey) && e.code === "KeyZ" && !typing) { e.preventDefault(); push({ op: e.shiftKey ? "redo" : "undo" }); }
  else if ((e.ctrlKey || e.metaKey) && e.code === "KeyY" && !typing) { e.preventDefault(); push({ op: "redo" }); }
  else if (e.code === "Space" && !typing && document.activeElement.tagName !== "BUTTON") { e.preventDefault(); playPause(); }
});

/* בחלונות לחיצה כפולה בוחרת גם את הרווח שאחרי המילה, ואז ההקלדה מדביקה שתי מילים. כאן נבחרת רק המילה. */
document.addEventListener("dblclick", e => {
  const t = e.target;
  if (!/^(TEXTAREA|INPUT)$/.test(t.tagName) || t.type === "range") return;
  let a = t.selectionStart, b = t.selectionEnd;
  while (b > a && /\s/.test(t.value[b - 1])) b--;
  if (b !== t.selectionEnd) t.setSelectionRange(a, b);
});

/* ---------- לשונית התמונות ---------- */
const sentenceAt = m => live().filter(l => l.a < m.b - 0.02 && l.b > m.a + 0.02).map(textOf).join(" ");
function pictures() {
  const box = $("#p-pic"), D = S.data;
  S.late = box.contains(document.activeElement) && document.activeElement.tagName === "TEXTAREA";          // באמצע כתיבה לא מציירים מחדש; המעקב ישלים אחר כך
  if (S.late) return;
  const A = D.pics || {}, T = D.timeline, B = [...D.doc.broll].sort((a, b) => a.a - b.a), top = box.scrollTop, P = B.filter(m => m.prompt && !m.real && !m.file), N = numbers(B);
  box.innerHTML = `${A.on ? making(A) : ""}<button class="drop bulk ${A.on ? "low" : ""}" id="bulk"><b>${A.on ? "יש לך תמונות או סרטונים משלך? גרור לכאן" : "גרור לכאן את כל התמונות והסרטונים יחד"}</b><span>אשבץ אותם לפי המספר או המילים שבשם הקובץ, או לפי הסדר</span></button>
    <p class="help"><span>לא חובה למלא הכול. ברגע בלי תמונה פשוט רואים אותך מדבר.</span>${P.length > 1 && !A.on ? `<button class="btn small" id="cpall">העתק את כל התיאורים</button>` : ""}<button class="btn small" id="addm">+ הוסף רגע</button></p><div id="moms"></div>`;
  if ($("#faster")) $("#faster").onclick = settingsBox;
  $("#bulk").onclick = () => pick("image/*,video/*", true, bulk);
  dropZone($("#bulk"), bulk);
  if ($("#cpall")) $("#cpall").onclick = () => { push({ op: "b_number", nums: Object.fromEntries(B.map((m, i) => [m.id, N[i]])) }); copy(B.map((m, i) => m.prompt && !m.real && !m.file ? `${N[i]}. ${m.prompt}` : "").filter(Boolean).join("\n\n"), "כל התיאורים הועתקו"); };
  $("#addm").onclick = addMoment;
  const list = $("#moms");
  if (!B.length) list.innerHTML = `<p class="help">לא מצאתי רגע שתמונה באמת מוסיפה לו. אפשר להוסיף לבד.</p>`;
  B.forEach((m, i) => list.append(momCard(m, N[i], T.broll.find(b => b.id === m.id))));
  box.scrollTop = top;
  const nw = D.info && D.info.moment && $(`.mom[data-id="${D.info.moment}"]`);
  if (nw) { D.info = {}; nw.scrollIntoView({ block: "nearest" }); }
}
/* מה קורה עכשיו עם התמונות שהמערכת מכינה */
function making(A) {
  const n = S.data.state.making, u = unseen().length;
  const wait = A.minutes > 1 ? `, עוד ${A.minutes} דקות בערך` : "";
  const msg = A.offline && n ? `<b>אין כרגע אינטרנט.</b> התמונות יחכו, והסרטון מוכן גם בלעדיהן.`
    : n ? `<i class="spin"></i><b>${n === 1 ? "מכין תמונה אחת" : `מכין ${n} תמונות`}${wait}.</b> אפשר להמשיך לעבוד, ${n === 1 ? "היא תיכנס" : "הן ייכנסו"} לבד.${A.account ? "" : ` <button class="btn small ghost" id="faster">איך לזרז?</button>`}`
      : u ? `<b>${u === 1 ? "תמונה חדשה אחת מחכה" : `${u} תמונות חדשות מחכות`} למבט שלך.</b> מתאימה? לוחצים "✓ טובה". לא מתאימה? "תמונה אחרת" או "הסר".`
        : A.account && !A.clips && Object.values(A.jobs).some(j => j.st === "clip") ? `התמונות מוכנות, ונעות בעדינות. המכסה החינמית לקטעי וידאו נגמרה להיום. אפשר לאשר כבר עכשיו, או לחכות למחר לקטעים.`
          : `התמונות נוצרות לבד. אפשר להחליף, להסיר, או לשים קובץ משלך.`;
  return `<div class="mk ${n && !A.offline ? "run" : u ? "new" : ""}">${msg}</div>`;
}
const pic = async (id, what) => { const pid = S.pid; try { await flush(); late(pid, await call(`/api/p/${pid}/pic`, { do: what, id })); } catch (e) { toast(e.message, true); } };
/* אחרי שהתיאורים הועתקו עם מספרים, "תמונה 3" היא תמיד אותו רגע – גם אם נוסף או נמחק רגע לפניו */
function numbers(B) { let top = Math.max(0, ...B.map(m => m.num || 0)); return B.map((m, i) => m.num || (top ? ++top : i + 1)); }
const noRoom = m => {
  const T = S.data.timeline, l = live().find(l => l.a < m.b - 0.02 && l.b > m.a + 0.02), c = l && T.cap[l.id];
  return c && c[0] > T.logos - 0.75 ? "כאן עולים הלוגואים של הסיום, ולכן רואים אותך" : "אין כאן מקום: תמונה אחרת תופסת את הזמן הזה";
};
function momCard(m, num, t) {
  const f = S.data.files[m.file], lib = !f && S.data.library[m.id] || [], full = !!f;
  const A = S.data.pics || {}, j = (A.jobs || {})[m.id] || {}, auto = A.on && !m.real, own = full && f.ai, work = auto && !m.noai && !!j.go && (!full || own || j.old === m.file), said = sentenceAt(m);
  const say = work && full ? "מכין תמונה אחרת. הזאת נשארת עד שהיא תהיה מוכנה." : work ? "" : j.st === "fail" && !full ? `לא יצאה תמונה מספיק טובה${(j.why || []).length ? ` (${esc(j.why.join(", "))})` : ""}. ברגע הזה פשוט יראו אותך מדבר.` : j.st === "need" && !full && !m.scene ? "כתוב מה רואים ברגע הזה, ואכין תמונה." : m.real && !full ? "כאן מתאים רק צילום אמיתי, ולכן אני לא יוצר תמונה." : "";
  const tag = own ? `<u class="${f.ok ? "" : "look"}">${f.ok ? "" : "חדש · "}${f.kind === "video" ? "קטע AI" : "תמונת AI"}</u>` : full && f.kind === "video" ? "<u>סרטון</u>" : "";
  const n = make(`<div class="mom ${own && !f.ok ? "new" : ""}" data-id="${m.id}"><div class="slot ${full ? "full" : ""}" tabindex="0">${full ? tag + (work ? `<i class="spin over"></i>` : "") : work ? `<span><i class="spin"></i><br>מכין תמונה</span>` : "גרור לכאן<br>תמונה או סרטון"}</div><div class="txt">
    <button class="say">${num}. ”${esc(said)}“<span>${t ? `${clock(t.s)} · ${(t.e - t.s).toFixed(1)} שנ'` : said ? noRoom(m) : "המשפט הוצא"}</span></button>
    <textarea placeholder="מה רואים ברגע הזה?">${esc(m.scene || "")}</textarea>
    ${lib.length ? `<div class="libr">מסרטונים קודמים: ${lib.map((r, k) => `<button data-l="${k}" title="${esc(r.name)}" style="background-image:url('/lib/${encodeURIComponent(r.file)}.jpg')"></button>`).join("")}</div>` : ""}
    ${say ? `<p class="say2">${say}</p>` : ""}
    <div class="do">${own && !f.ok ? `<button class="btn small good" data-m="good">✓ טובה</button>` : ""}${auto && !work && t && (full || m.scene || A.account) ? `<button class="btn small" data-m="again">${own ? "תמונה אחרת" : full ? "צור תמונה במקום" : j.st === "fail" ? "נסה שוב" : "צור תמונה"}</button>` : ""}${own && f.still ? `<button class="btn small" data-m="calm">בלי תנועה</button>` : ""}${!A.on && m.prompt && !m.real && !full ? `<button class="btn small" data-m="copy">העתק תיאור ליצירת תמונה</button>` : ""}<button class="btn small" data-m="pick">${own ? "קובץ שלי" : full ? "החלף קובץ" : "בחר קובץ"}</button>${full ? `<button class="btn small" data-m="clear">${own ? "הסר" : "הסר קובץ"}</button><button class="btn small" data-m="less" title="קצר יותר">−</button><button class="btn small" data-m="more" title="ארוך יותר">+</button>` : ""}<button class="btn small ghost" data-m="del">מחק רגע</button></div></div></div>`);
  const slot = $(".slot", n), up = files => attach(m.id, files);
  if (full) {
    const bw = 108, bh = 192, s = Math.max(bw / f.w, bh / f.h), vw = bw / (f.w * s), vh = bh / (f.h * s), fo = m.focus || [0.5, 0.45];
    const l = clamp(fo[0] - vw / 2, 0, 1 - vw), tp = clamp(fo[1] - vh / 2, 0, 1 - vh);
    slot.style.backgroundImage = `url('/m/${S.pid}/media/${f.thumb}')`;
    slot.style.backgroundSize = `${f.w * s}px ${f.h * s}px`;
    slot.style.backgroundPosition = `${-l * f.w * s}px ${-tp * f.h * s}px`;
    slot.title = "לחיצה על החלק החשוב בתמונה שומרת אותו במרכז. גרירה לרגע אחר מחליפה ביניהם";
    slot.draggable = true;
    slot.ondragstart = e => e.dataTransfer.setData("text/x-moment", m.id);
    slot.onclick = e => { const r = slot.getBoundingClientRect(); push({ op: "b_focus", id: m.id, x: l + vw * (e.clientX - r.left) / r.width, y: tp + vh * (e.clientY - r.top) / r.height }); seeMoment(m.id); };
  } else slot.onclick = () => pick("image/*,video/*", false, up);
  dropZone(n, up);
  n.addEventListener("drop", e => { const o = e.dataTransfer.getData("text/x-moment"); if (o && o !== m.id) push({ op: "b_swap", id: m.id, with: o }); });
  $(".say", n).onclick = () => seeMoment(m.id, true);
  $("textarea", n).onchange = e => push({ op: "b_scene", id: m.id, text: e.target.value, a: m.a, b: m.b });
  $$("[data-l]", n).forEach(b => b.onclick = async () => { const pid = S.pid; try { if (late(pid, await call(`/api/p/${pid}/library`, { moment: m.id, file: lib[+b.dataset.l].file }))) seeMoment(m.id); } catch (e) { toast(e.message, true); } });
  $$("[data-m]", n).forEach(b => b.onclick = () => {
    const len = t ? t.e - t.s : 2.5;
    switch (b.dataset.m) {
      case "copy": return copy(m.prompt, "התיאור הועתק. אפשר להדביק בכל מחולל תמונות");
      case "pick": return pick("image/*,video/*", false, up);
      case "good": case "again": case "calm": return void pic(m.id, b.dataset.m);
      case "clear": return push({ op: "b_clear", id: m.id });
      case "less": return push({ op: "b_len", id: m.id, value: len - 0.5 });
      case "more": return push({ op: "b_len", id: m.id, value: len + 0.5 });
      case "del": return push({ op: "b_del", id: m.id });
    }
  });
  return n;
}
function seeMoment(id, play) {
  const b = S.data.timeline.broll.find(b => b.id === id);
  if (!b || !S.pv) return;
  V.currentTime = play ? Math.max(0, b.s - 0.6) : b.s + 0.15;
  play ? V.play().catch(() => { }) : V.pause();
  draw();
}
async function attach(id, files) {
  if (files.length > 1) return bulk(files);
  const pid = S.pid;          // אפשר לעבור לסרטון אחר באמצע ההעלאה: הקובץ נכנס לסרטון שממנו התחילה
  toast("מעלה…", false, true);
  try { await flush(); const here = late(pid, await send(`/api/p/${pid}/upload?name=${encodeURIComponent(files[0].name)}&to=${id}`, files[0])); toast("שובץ"); if (here) seeMoment(id); }
  catch (e) { toast(e.message, true); }
}
async function bulk(files) {
  const pid = S.pid, ids = [], bad = [];
  await flush();
  files.sort((a, b) => a.name.localeCompare(b.name, "he", { numeric: true }));
  for (const [i, f] of files.entries()) {
    toast(`מעלה ${i + 1} מתוך ${files.length}`, false, true);
    try { ids.push((await send(`/api/p/${pid}/upload?name=${encodeURIComponent(f.name)}&to=none`, f)).file); } catch (e) { bad.push(e.message); }
  }
  if (!ids.length) return void (bad.length && toast(bad[0], true));
  try {
    const r = await call(`/api/p/${pid}/assign`, { files: ids });
    late(pid, r);
    const left = (r.info.left || []).length, n = ids.length - left;
    toast([n === 1 ? "קובץ אחד שובץ." : n ? `שובצו ${n} קבצים.` : "לא נשאר רגע פנוי לקבצים האלה.", left && n ? `ל-${left} לא נשאר רגע פנוי.` : "", bad[0] || (left ? "" : "כדאי להציץ בתצוגה")].filter(Boolean).join(" "), !!bad.length);
  } catch (e) { toast(e.message, true); }
}
function addMoment() {
  const has = l => S.data.doc.broll.some(m => l.a < m.b - 0.02 && l.b > m.a + 0.02);
  const m = modal(`<h3>על איזה משפט?</h3><div id="pl">${live().map(l => `<button class="btn small" style="display:block;width:100%;text-align:start;margin-bottom:6px" ${has(l) ? "disabled" : ""} data-line="${l.id}">${esc(textOf(l))}${has(l) ? " · כבר יש כאן רגע" : ""}</button>`).join("")}</div>`);
  $$("[data-line]", m).forEach(b => b.onclick = () => { push({ op: "b_add", line: b.dataset.line }); closeModal(); });
}

/* ---------- לשונית המנגינה ---------- */
const LEVEL = { soft: "עדינה", mid: "רגילה", strong: "מורגשת" };
const M = { rows: null, wave: null, hits: null, q: "", t: 0, wait: "" };          // rows: מה שבתיקייה, hits: תוצאות החיפוש בדרייב
const music = () => S.data.doc.music;
const byName = f => String(f).split("/").pop().replace(/\.\w+$/, "").replace(/_/g, " ").trim();
async function musicPane(soft) {
  const box = $("#p-mus");
  if (!$("#m-now", box)) {
    box.innerHTML = `<div id="m-now"></div><h4>המנגינות שלי<button class="btn small ghost" id="m-dir">פתח את התיקייה</button></h4><div id="m-list"></div>
      <button class="drop bulk low" id="m-add"><b>גרור לכאן מנגינה מהמחשב</b><span>או לחץ לבחירת קובץ. היא נשמרת גם לסרטונים הבאים</span></button>
      <h4><label for="m-q">ניגוני חב"ד מהדרייב</label></h4><input type="search" id="m-q" placeholder="שם של ניגון, או קישור לתיקייה אחרת בדרייב" autocomplete="off" spellcheck="false">
      <div id="m-hits"></div><p class="help">אלה הקלטות של אמנים, והרשתות עלולות לזהות חלק מהן ולהשתיק את הסרטון.</p>`;
    $("#m-dir").onclick = () => call("/api/open-music", {}).catch(e => toast(e.message, true));
    $("#m-add").onclick = () => pick("audio/*,video/*,.wma,.amr,.opus", false, addTune);
    dropZone($("#m-add"), addTune);
    const q = $("#m-q");
    q.value = M.q;
    q.oninput = () => { clearTimeout(M.t); M.t = setTimeout(() => find(q.value), 260); };
    q.onkeydown = e => { if (e.key === "Enter") { clearTimeout(M.t); find(q.value); } };
    soft = false;
  }
  nowCard(); tuneList();
  if (soft) return;
  if (M.hits) hitList(); else find(M.q);
  try { tunesIn(await call("/api/tunes")); } catch (e) { toast(e.message, true); }
}
function tunesIn(r) { Object.assign(M, r); if (S.screen === "edit" && S.tab === "mus" && $("#m-now")) { nowCard(); tuneList(); } return r.added; }
/* מה נבחר לסרטון הזה: עוצמה, מאיפה להתחיל, והאם לשמור לסרטונים הבאים */
function nowCard() {
  const m = music(), box = $("#m-now"), b = S.data.timeline.bed, U = M.usual, same = m && U && U.name === m.name;
  if (!box) return;          // הלשונית עוד לא נפתחה
  const quiet = U && M.quiet ? `<p class="help">בימי ${esc(M.quiet)} המערכת לא מוסיפה מנגינה לבד. אפשר לבחור כאן בכל זאת.</p>` : "";
  const html = !m ? `<div class="mk">בסרטון הזה אין מנגינה. אפשר לבחור אחת מכאן, והיא תתנגן בשקט מתחת לדיבור ותיגמר יחד איתו.${U ? `<p class="help keep"><span>המנגינה הקבועה לסרטונים הבאים: <b><bdi>${esc(U.title)}</bdi></b></span><button class="btn small ghost" data-t="stop">בטל</button></p>` : ""}${quiet}</div>`
    : `<div class="mk tune"><div class="hd"><b>♪ <bdi>${esc(byName(m.name))}</bdi></b><span>${b && b.err ? `<em>${esc(b.err)}</em>` : b && !b.file ? `<i class="spin"></i>מכין…` : ""}</span><button class="btn small navy" data-t="hear">▶ לשמוע עם הסרטון</button><button class="btn small ghost" data-t="none">בלי מנגינה</button></div>
      <div class="lv"><span>עוצמה</span>${Object.entries(LEVEL).map(([k, t]) => `<button class="${m.level === k ? "on" : ""}" data-l="${k}">${t}</button>`).join("")}</div>
      <div class="wave" id="m-wave" title="לחיצה בוחרת מאיפה המנגינה מתחילה"></div><p class="help"><span id="m-at"></span><span>לחיצה על הפס בוחרת קטע אחר</span></p>
      <label class="keep"><input type="checkbox" id="m-all" ${same ? "checked" : ""}><span>המנגינה הזאת גם בסרטונים הבאים</span></label>${same ? quiet : ""}</div>`;
  if (M.now !== html) { M.now = html; box.innerHTML = html; } else if (!m || $("#m-wave").children.length) return void (m && wave());
  $$("[data-t]", box).forEach(x => x.onclick = () => ({ hear: hearAll, none: () => { hush(); push({ op: "music", name: "" }); delete S.data.doc.music; nowCard(); tuneList(); }, stop: () => usual(null) })[x.dataset.t]());
  if (!m) return;
  $$("[data-l]", box).forEach(x => x.onclick = () => { m.level = x.dataset.l; push({ op: "music", level: m.level }); usualToo(); nowCard(); });
  $("#m-all").onchange = e => usual(e.target.checked ? music() : null);
  wave();
}
const usual = m => call("/api/settings", { music: m && { name: m.name, start: m.start, level: m.level } }).then(() => call("/api/tunes")).then(tunesIn).catch(e => { M.now = ""; nowCard(); toast(e.message, true); });
const usualToo = () => { const m = music(); if (m && M.usual && M.usual.name === m.name) usual(m); };
async function wave() {
  const m = music(), box = $("#m-wave");
  if (!M.wave || M.wave.file !== m.file) {
    const file = m.file;
    if (M.waving === file || Q.list.length || Q.busy) return;          // עוד נשמר: נצייר כשהתשובה תגיע
    M.waving = file;
    try { M.wave = { file, ...await call(`/api/p/${S.pid}/wave`) }; } catch (e) { M.waving = ""; return; }
    M.waving = "";
    if (S.tab === "mus" && S.data && music()) nowCard();
    return;
  }
  const W = M.wave, n = W.bars.length, total = S.data.timeline.total;
  if (box.children.length !== n) box.innerHTML = W.bars.map(v => `<i style="height:${v}%"></i>`).join("");
  const mark = at => { [...box.children].forEach((x, i) => { const t = (i + 0.5) / n * W.dur; x.className = (t >= at && t < at + total) || (at + total > W.tail && t >= W.lead && t < W.lead + at + total - W.tail) ? "on" : ""; }); $("#m-at").textContent = `מתחילה ב-${clock(at)} מתוך ${clock(W.dur)}`; };
  mark(m.start);
  const at = e => { const r = box.getBoundingClientRect(); return clamp((e.clientX - r.left) / r.width * W.dur, 0, Math.max(0, W.dur - 3)); };
  box.onpointerdown = e => { box.setPointerCapture(e.pointerId); M.drag = true; mark(at(e)); };
  box.onpointermove = e => { if (M.drag) mark(at(e)); };
  box.onpointerup = e => { if (!M.drag) return; M.drag = false; m.start = Math.round(at(e) * 100) / 100; hush(); V.pause(); S.hear = true; push({ op: "music", start: m.start }); usualToo(); };
}
/* להאזנה לבד, לפני שבוחרים */
function hush() { const a = $("#tune"); a.pause(); a.dataset.k = ""; if (a.hasAttribute("src")) { a.removeAttribute("src"); a.load(); } $$(".tun .on").forEach(b => { b.className = "icon"; b.textContent = "▶"; }); }
async function sample(b, k, url) {
  const a = $("#tune"), was = a.dataset.k === k && !a.paused;
  hush();
  if (was) return;
  V.pause(); a.dataset.k = k; b.className = "icon on"; b.innerHTML = `<i class="spin"></i>`;
  try {
    a.src = typeof url === "string" ? url : await url();
    if (a.dataset.k !== k) return;
    await a.play();
    $$(".tun [data-p]").forEach(x => { if (x.dataset.p === k) { x.className = "icon on"; x.textContent = "❚❚"; } });
  } catch (e) { if (a.dataset.k === k) { hush(); toast(/play|source|supported/i.test(e.message) ? "לא הצלחתי לנגן. כדאי לנסות מנגינה אחרת, או לבדוק את החיבור לאינטרנט" : e.message, true); } }
}
function hearAll() { hush(); V.currentTime = 0; const b = S.data.timeline.bed; if (b && b.file && !Q.list.length && !Q.busy) V.play().catch(() => { }); else S.hear = true; }
function choose(f) { hush(); V.pause(); S.hear = true; M.wave = null; S.data.doc.music = { name: f, level: (music() || {}).level || "mid", start: 0 }; push({ op: "music", name: f }); nowCard(); tuneList(); $("#p-mus").scrollTop = 0; }
const tunRow = (k, name, sub, on, album, calm) => `<div class="tun ${on ? "sel" : ""}"><button class="icon" data-p="${esc(k)}" title="להאזין">▶</button><span class="nm"><bdi>${esc(name)}</bdi><small>${album == null ? esc(sub) : `<button data-d="${album}"><bdi>${esc(sub)}</bdi></button>${calm ? " · בלי שירה" : ""}`}</small></span>${on ? `<b class="ok">✓ נבחרה</b>` : `<button class="btn small" data-c="${esc(k)}">בחר</button>`}</div>`;
function tuneList() {
  const box = $("#m-list"), m = music(), R = M.rows;
  if (!box) return;
  const html = !R ? `<p class="help">טוען…</p>` : !R.length ? `<p class="help">התיקייה "${esc(M.folder)}" עוד ריקה.</p>` : R.map(r => tunRow(r.f, r.name, [r.dir, r.dur ? clock(r.dur) : ""].filter(Boolean).join(" · "), m && m.name === r.f)).join("");
  if (box.dataset.h === html) return;
  box.dataset.h = html; box.innerHTML = html;
  $$("[data-p]", box).forEach(b => b.onclick = () => sample(b, b.dataset.p, "/tune?f=" + encodeURIComponent(b.dataset.p)));
  $$("[data-c]", box).forEach(b => b.onclick = () => choose(b.dataset.c));
}
async function addTune(files) {
  const pid = S.pid;
  toast("מעלה…", false, true);
  try { const f = tunesIn(await send(`/api/tunes/add?name=${encodeURIComponent(files[0].name)}`, files[0])); toast("המנגינה נשמרה"); if (pid === S.pid && S.screen === "edit") choose(f); }
  catch (e) { toast(e.message, true); }
}
async function find(q, d) {
  const no = M.no = (M.no || 0) + 1;
  M.q = q;
  if (/google\.com/.test(q)) $("#m-hits").innerHTML = `<p class="help"><i class="spin"></i>פותח את הקישור…</p>`;
  let r;
  try { r = await call(`/api/niggunim?q=${encodeURIComponent(q)}${d == null ? "" : "&d=" + d}`); } catch (e) { r = { rows: [], err: e.message }; }
  if (no !== M.no || !$("#m-hits")) return;
  M.hits = r; hitList();
}
function hitList() {
  const box = $("#m-hits"), r = M.hits, m = music(), have = m && byName(m.name);
  box.innerHTML = r.err ? `<p class="help">${esc(r.err)}</p>` : r.albums ? `<p class="help"><span>שקטים, בלי שירה:</span>${r.albums.map(a => `<button class="btn small" data-d="${a.d}">${esc(a.name)}</button>`).join("")}<span>או לחפש בין ${r.all.toLocaleString("he")} ניגונים</span></p>`
    : `${r.title ? `<p class="help"><b><bdi>${esc(r.title)}</bdi></b><button class="btn small ghost" data-b>חזרה</button></p>` : ""}${r.rows.length ? r.rows.map(x => x.folder ? `<div class="tun"><button class="fold" data-u="${esc(x.id)}">📁 <bdi>${esc(x.name)}</bdi></button></div>` : tunRow(x.id, x.name, x.album, have === byName(x.file), x.d, x.calm)).join("") : `<p class="help">לא מצאתי. אפשר לנסות מילה אחת מהשם.</p>`}${r.more ? `<p class="help">ועוד ${r.more}. כדאי להוסיף מילה לחיפוש.</p>` : ""}`;
  const row = id => r.rows.find(x => x.id === id);
  $$("[data-d]", box).forEach(b => b.onclick = () => find("", b.dataset.d));
  $$("[data-u]", box).forEach(b => b.onclick = () => find("https://drive.google.com/drive/folders/" + b.dataset.u));
  if ($("[data-b]", box)) $("[data-b]", box).onclick = () => { const v = $("#m-q").value; find(/google\.com/.test(v) && v === M.q ? ($("#m-q").value = "") : v); };
  const plays = f => /\.(mp3|m4a|aac|wav|ogg|oga|opus|flac)$/i.test(f);          // מתנגן כבר בזמן שהוא יורד. פורמט ישן מומר קודם
  $$("[data-p]", box).forEach(b => b.onclick = () => { const x = row(b.dataset.p); sample(b, x.id, plays(x.file) ? `/tune?g=${x.id}&n=${encodeURIComponent(x.file)}` : async () => "/tune?c=" + (await call("/api/niggun", { id: x.id, file: x.file })).c); });
  $$("[data-c]", box).forEach(b => b.onclick = async () => {
    const pid = S.pid, x = row(b.dataset.c);
    b.disabled = true; b.innerHTML = `<i class="spin"></i>`;
    try { const f = tunesIn(await call("/api/niggun", { id: x.id, file: x.file, keep: 1 })); if (pid === S.pid && S.screen === "edit") { choose(f); hitList(); } }
    catch (e) { b.disabled = false; b.textContent = "בחר"; toast(e.message, true); }
  });
}
/* המנגינה בתצוגה: קובץ נפרד שמתנגן יחד עם הסרטון, באותו מקום ובאותה עוצמה כמו בסרטון הסופי */
function loadBed() {
  const T = S.data.timeline, b = T.bed, a = $("#bed");
  if (S.pv && S.pv.sig !== T.sig && b) return;          // התצוגה הקודמת ממשיכה עם המנגינה שלה עד שהחדשה מוכנה
  const url = b && b.file ? `/m/${S.pid}/${b.file}` : "";
  if (b) a.volume = clamp(b.gain, 0, 1);
  if ((a.dataset.u || "") !== url) { a.dataset.u = url; if (url) a.src = url; else { a.pause(); a.removeAttribute("src"); a.load(); } }
  if (b && b.err) S.hear = false;
  if (url && S.hear && S.pv) { S.hear = false; if (S.tab === "mus") { V.currentTime = 0; V.play().catch(() => { }); } }
}
function bedSync() {
  const a = $("#bed");
  if (!a.dataset.u || a.readyState < 1) return;
  if (V.paused) { if (!a.paused) a.pause(); }
  else if (a.paused && V.currentTime < a.duration - 0.05) a.play().catch(() => { });
  if (Math.abs(a.currentTime - V.currentTime) > (V.paused ? 0.03 : 0.2) && !a.seeking && V.currentTime < a.duration) a.currentTime = V.currentTime;
}

/* ---------- לשונית השער והתיאור ---------- */
const NET = { instagram: "אינסטגרם ופייסבוק", tiktok: "טיקטוק", youtube: "יוטיוב שורטס (כותרת)", whatsapp: "וואטסאפ" };
function coverPane(soft) {
  const box = $("#p-cov"), D = S.data.doc, c = D.cover;
  if (!$(".cov", box)) {
    box.innerHTML = `<div class="cov"><div class="show"><div class="stage" id="cst"></div></div><div class="opt"><label for="ctext">משפט הפתיחה על השער</label><input type="text" id="ctext" spellcheck="false">
      <p class="help" style="margin-top:8px">לחיצה על מילה בשער מדגישה אותה בזהב</p><label>תמונה</label><div class="pics" id="cpics"></div><button class="btn small" id="cown">תמונה אחרת מהמחשב</button>
      <button class="btn small" id="cside">העבר את הלוגו לצד השני</button></div></div><div class="txts" id="txts"></div>`;
    $("#ctext").oninput = e => { const T = tokens(e.target.value), M = match(T, c.words); S.data.doc.cover.words = T.map((t, i) => ({ g: 0, h: 0, ...(M[i] || {}), t })); push({ op: "cover", text: e.target.value }); drawCover(); };
    $("#cown").onclick = () => pick("image/*", false, async f => { const pid = S.pid; try { await flush(); late(pid, await send(`/api/p/${pid}/upload?name=${encodeURIComponent(f[0].name)}&to=cover`, f[0])); } catch (e) { toast(e.message, true); } });
    $("#cside").onclick = () => push({ op: "side", side: S.data.doc.side === "left" ? "right" : "left" });
    $("#cst").onclick = e => { const w = e.target.closest(".w"); if (w) push({ op: "cover", hl: +w.dataset.k }); };
    $("#txts").innerHTML = Object.entries(NET).map(([k, t]) => `<div class="box"><div class="hd"><label for="t-${k}">${t}</label><button class="btn small" data-c="${k}">העתק</button></div><textarea id="t-${k}" spellcheck="false"></textarea></div>`).join("");
    $$("[data-c]", box).forEach(b => b.onclick = () => copy($("#t-" + b.dataset.c).value));
    for (const k in NET) $("#t-" + k).oninput = e => { S.data.doc.texts[k] = e.target.value; push({ op: "texts", key: k, value: e.target.value }); };
  }
  const ct = $("#ctext");
  if (document.activeElement !== ct) ct.value = c.words.map(w => w.t).join(" ");
  const pk = JSON.stringify([c.cands, c.t, c.photo]);
  if (S.picKey !== S.pid + pk || !$("#cpics").children.length) {
    S.picKey = S.pid + pk;
    $("#cpics").innerHTML = (c.cands || [c.t]).map(t => `<button data-t="${t}" class="${!c.photo && Math.abs(t - c.t) < 0.01 ? "on" : ""}" style="background-image:url('/m/${S.pid}/frame?t=${t}&w=270')" aria-label="תמונה לשער"></button>`).join("");
    $$("#cpics button").forEach(b => b.onclick = () => { c.t = +b.dataset.t; delete c.photo; push({ op: "cover", t: +b.dataset.t }); drawCover(); });
  }
  for (const k in NET) { const t = $("#t-" + k); if (document.activeElement !== t && t.value !== (D.texts[k] || "")) t.value = D.texts[k] || ""; }
  drawCover();
}
async function drawCover() {
  const c = S.data.doc.cover, f = c.photo && S.data.files[c.photo], st = $("#cst");
  if (!st) return;
  await fontsReady;
  Stage.cover(st, { photo: f ? `/m/${S.pid}/media/${f.view}` : `/m/${S.pid}/frame?t=${c.t}&w=1080`, pos: f ? "50% 30%" : "50% 0", side: S.data.doc.side || "right", words: c.words, nogea: crest("nogea"), chabad: crest("chabad_cover") });
}

/* ---------- חלונות ---------- */
function modal(html, lock, bare) {
  const m = $("#modal");
  m.innerHTML = `<div class="box" role="dialog" aria-modal="true">${html}${lock || bare ? "" : `<div class="foot"><button class="btn" data-do="close">סגור</button></div>`}</div>`;
  m.hidden = false;
  m.onclick = e => { if (e.target === m && !lock) closeModal(); };
  return m;
}
function closeModal() { $("#modal").hidden = true; }
function settingsBox() {
  const s = S.state.settings, H = S.state.hidden || [], o = (v, t, d) => `<label class="opt"><input type="radio" name="mode" value="${v}" ${s.mode === v ? "checked" : ""}><span>${t}<small>${d}</small></span></label>`;
  const m = modal(`<h3>הגדרות</h3>${o("auto", `בדיקה ב-${s.review_first} הסרטונים הראשונים, ואחר כך לבד`, `עד עכשיו אישרת ${S.state.approved}`)}${o("review", "תמיד לחכות לבדיקה שלי", "כל סרטון עוצר במסך הבדיקה")}${o("alone", "לעבוד לבד, בלי לחכות", "הסרטון יוצא מיד, ואפשר לתקן אחר כך")}
    <hr style="border:0;border-top:1px solid var(--line)"><label class="opt"><input type="checkbox" id="s-zoom" ${s.zoom ? "checked" : ""}><span>תקריב קל בחיתוכים<small>מסתיר את הקפיצה בין משפט למשפט</small></span></label>
    <hr style="border:0;border-top:1px solid var(--line)"><label class="opt"><input type="checkbox" id="s-pics" ${s.pics ? "checked" : ""}><span>להכין לבד תמונות וקטעים<small>בשירותים חינמיים באינטרנט. נשלח תיאור של התמונה, ועם חשבון גם משפטי הכתוביות. הצילום והקול שלך לא יוצאים מהמחשב</small></span></label><div id="acc" ${s.pics ? "" : "hidden"}></div>
    ${H.length ? `<hr style="border:0;border-top:1px solid var(--line)"><p class="help">סרטונים שהסרת מהרשימה</p>${H.map(h => `<p class="back"><span class="grow">${esc(h.name)}</span><button class="btn small" data-back="${h.id}">החזר לרשימה</button>${h.only ? `<button class="btn small ghost" data-kill="${h.id}">מחק לתמיד</button>` : ""}</p>`).join("")}` : ""}`);
  const put = b => call("/api/settings", b).then(r => { Object.assign(s, r); S.homeKey = null; }).catch(e => toast(e.message, true));
  $$("[name=mode]", m).forEach(r => r.onchange = () => put({ mode: r.value }));
  $("#s-zoom").onchange = e => put({ zoom: e.target.checked });
  $("#s-pics").onchange = e => { put({ pics: e.target.checked }); $("#acc").hidden = !e.target.checked; };
  call("/api/account").then(accountBox).catch(() => { });
  $$("[data-back]", m).forEach(b => b.onclick = async () => { try { await call(`/api/p/${b.dataset.back}/unhide`, {}); closeModal(); toast("הוחזר לרשימה"); S.homeKey = null; poll(); } catch (e) { toast(e.message, true); } });
  $$("[data-kill]", m).forEach(b => b.onclick = () => {          // הצילום כבר לא בתיקייה, והעותק כאן הוא האחרון: שואלים לפני שמוחקים
    const h = H.find(x => x.id === b.dataset.kill);
    const q = modal(`<h3>למחוק לתמיד?</h3><p>”${esc(h.name)}“: הצילום כבר לא בתיקייה, והעותק של המערכת הוא האחרון. יימחקו הצילום, הכתוביות והתיקונים, ואי אפשר יהיה לערוך את הסרטון שוב. סרטון מוכן שכבר יצא נשאר בתיקייה שלו.</p><div class="foot"><button class="btn" id="k-no">לא, להשאיר</button><button class="btn ghost" id="k-yes">כן, למחוק לתמיד</button></div>`, false, true);
    $("#k-no", q).onclick = () => settingsBox();
    $("#k-yes", q).onclick = async () => { try { await call(`/api/p/${h.id}/forget`, {}); closeModal(); toast("נמחק"); S.homeKey = null; poll(); } catch (e) { toast(e.message, true); } };
  });
}
/* חשבון חינמי שמזרז את התמונות ובודק אותן. אפשר גם בלעדיו */
function accountBox(a) {
  const box = $("#acc");
  if (!box) return;
  const form = `<ol><li>פותחים חשבון חינמי באתר Cloudflare. לא מבקשים כרטיס אשראי. <button class="btn small" data-go="signup">פתח את האתר</button></li>
      <li>בעמוד הזה לוחצים <b dir="ltr">Use REST API</b>, אחר כך <b dir="ltr">Create a Workers AI API Token</b> ואז <b dir="ltr">Create API Token</b>. <button class="btn small" data-go="token">פתח את העמוד</button></li>
      <li>מעתיקים משם את שני הקודים ומדביקים כאן:</li></ol>
    <div class="codes"><input id="a-id" dir="ltr" placeholder="Account ID" autocomplete="off" spellcheck="false"><input id="a-tok" dir="ltr" type="password" placeholder="API Token" autocomplete="off"><button class="btn navy" id="a-ok">חבר</button></div><p class="say2" id="a-msg"></p>`;
  box.innerHTML = a.set && !a.bad ? `<p class="acc"><b>✓ החשבון החינמי מחובר.</b> ${a.full ? "המכסה של היום נגמרה, ומחר היא מתחדשת. עד אז אני ממשיך לאט יותר." : `היום נוצלו ${Math.round(a.used * 100)}% מהמכסה החינמית.`} <button class="btn small ghost" id="a-off">נתק</button></p>`
    : `<details class="acc" ${a.bad ? "open" : ""}><summary>${a.bad ? "<b>החשבון לא ענה.</b> כדאי להעתיק שוב את שני הקודים" : "<b>לזרז: תמונות תוך דקה במקום חצי שעה</b> (חשבון חינמי, פעם אחת, כחמש דקות)"}</summary>
      <p class="help">עם חשבון אני גם בודק כל תמונה לפני שהיא נכנסת, ובוחר את הרגעים מתוך כל הסרטון. לשם כך נשלחים לשירות גם משפטי הכתוביות.</p>${form}</details>`;
  $$("[data-go]", box).forEach(b => b.onclick = () => call("/api/go", { to: b.dataset.go }).catch(e => toast(e.message, true)));
  if ($("#a-off")) $("#a-off").onclick = async () => accountBox(await call("/api/account", { forget: true }));
  if ($("#a-ok")) $("#a-ok").onclick = async e => {
    e.target.disabled = true; $("#a-msg").textContent = "בודק…";
    try { accountBox(await call("/api/account", { a: $("#a-id").value, b: $("#a-tok").value })); toast("החשבון מחובר"); }
    catch (x) { e.target.disabled = false; $("#a-msg").textContent = x.message; }
  };
}
/* לוגו ופרטים: כל שינוי נשמר מיד. המסך נבנה פעם אחת, ואחרי שמירה רק מתעדכן, כדי שלחיצה או הקלדה לא ייעלמו באמצע */
function brandBox() {
  const light = c => [.299, .587, .114].reduce((n, w, i) => n + w * parseInt(c.slice(1 + 2 * i, 3 + 2 * i), 16), 0) > 130;
  const pic = (k, t, d) => `<div class="br" data-row="${k}"><span class="pic"></span><span class="grow"><b>${t}</b><small>${d}</small></span><button class="btn small navy" data-swap>החלף</button>${k === "anim" ? `<button class="btn small" data-drop>בלי הנפשה</button>` : ""}<button class="btn small ghost" data-reset="${k}">החזר את המקורי</button></div>`;
  const hue = (k, t) => `<div class="br"><b class="grow">${t}</b>${Object.entries(S.brand.colors).filter(([, c]) => light(c) === (k === "hi")).map(([n, c]) => `<button class="dot" style="background:${c}" title="${n}" aria-label="${n}" data-hue="${k}" data-c="${c}"></button>`).join("")}<input type="color" data-any="${k}" title="צבע אחר" aria-label="צבע אחר"><button class="btn small ghost" data-reset="${k}">החזר</button></div>`;
  const m = modal(`<h3>לוגו ופרטים</h3><div class="shots">${["בסרטון", "בסוף", "בשער"].map((t, i) => `<figure><div class="mini"><div class="stage" id="bs${i}"></div></div><figcaption>${t}</figcaption></figure>`).join("")}</div>
    <p class="say2" id="b-note"></p>
    ${pic("nogea", "הלוגו הראשי", "בפינה, בסוף ובשער")}${pic("chabad", "הלוגו השני", "בסוף ובשער")}${pic("anim", "הלוגו המונפש", "סרטון קצר בעיגול שבסוף, עד שלוש שניות")}
    ${hue("hi", "צבע המילה המודגשת")}${hue("box", "הרקע של הכתובית")}
    <div class="br"><label class="grow keep"><input type="checkbox" id="b-corner"><b>לוגו בפינה לאורך הסרטון</b></label><select id="b-side" aria-label="באיזה צד"><option value="auto">בצד הפנוי</option><option value="right">תמיד מימין</option><option value="left">תמיד משמאל</option></select></div>
    ${"hats" in S.brand ? `<div class="br"><label class="grow keep"><input type="checkbox" id="b-hats"><span><b>לכל הגברים בתמונות יש כיסוי ראש</b><small>כיפה, כובע, קסקט או תרבוש, לפי המקום והתקופה. אצל גויים לפי העניין. לתמונות שיוכנו מעכשיו</small></span></label></div>` : ""}
    <label class="bt">האשטגים שנכנסים לכל סרטון<input type="text" id="b-tags" spellcheck="false"></label>
    <label class="bt">שורה קבועה בסוף כל תיאור<input type="text" id="b-ending" maxlength="200" placeholder="לא חובה. למשל: שבת שלום מכולנו"></label>
    <p class="help" style="margin-top:12px">כל שינוי נשמר מיד ונכנס לכל הסרטונים הבאים. הקבצים המקוריים שלך לא משתנים.</p>
    <div class="br"><span class="grow"><b>שיהיה אותו דבר גם בצ'אט של Claude</b><small>קובץ סקיל עם הלוגו והפרטים שכאן, ועם המילים שהמערכת למדה. מעלים אותו ב-Claude: ‏Customize, ‏Skills, ‏Add, ‏Upload skill</small></span><button class="btn small navy" id="b-skill">הכן קובץ</button></div>`);
  $(".box", m).classList.add("wide");
  $(".foot", m).append(make(`<button class="btn ghost" data-reset="">החזר הכול למקור</button>`));
  const P = S.state.projects.find(p => p.ready), back = P ? `/m/${P.id}/frame?t=${P.cover_t || 1}&w=270` : "";
  $$(".mini", m).forEach(x => { if (back) x.style.backgroundImage = `url('${back}')`; });
  const shots = async () => {
    await fontsReady;
    const b = S.brand, side = b.side === "left" ? "left" : "right", ws = [["כך", 0], ["נראית", 0], ["הדגשה", 1]].map(([t, h]) => ({ t, h, g: 0 })), [A, B, C] = [0, 1, 2].map(i => $("#bs" + i));
    if (!C) return;
    A.innerHTML = (b.corner ? Stage.corner(side, crest("nogea")) : "") + `<div class="cap-box"></div>`;
    B.innerHTML = Stage.endcard(side, crest("chabad")) + `<div class="cap-box"></div>` + (b.anim ? Stage.endlogo("", crest("anim")) : Stage.endlogo(crest("disc"), ""));
    for (const x of [A, B]) Stage.caption($(".cap-box", x), ws);
    const v = $("video", B);
    if (v) { v.loop = true; v.onerror = () => { v.closest(".endlogo").outerHTML = Stage.endlogo(crest("disc"), ""); }; v.play().catch(() => { }); }
    Stage.cover(C, { photo: back, pos: "50% 0", side, words: ws, nogea: crest("nogea"), chabad: crest("chabad_cover") });
  };
  const fill = () => {
    const b = S.brand;
    for (const k of ["nogea", "chabad", "anim"]) $(`[data-row="${k}"] .pic`, m).innerHTML = k !== "anim" ? `<img src="${crest(k)}" alt="">` : b.anim ? `<video src="${crest(k)}" muted loop autoplay playsinline></video>` : "<small>ללא</small>";
    $$("[data-reset]", m).forEach(x => x.hidden = x.dataset.reset ? !b.changed.includes(x.dataset.reset) : !b.changed.length);
    $("[data-drop]", m).hidden = !b.anim;
    $$("[data-hue]", m).forEach(x => x.classList.toggle("on", b[x.dataset.hue] === x.dataset.c));
    $$("[data-any]", m).forEach(x => x.value = b[x.dataset.any]);
    $("#b-corner").checked = b.corner; $("#b-side").value = b.side; $("#b-side").disabled = !b.corner;
    if ($("#b-hats")) $("#b-hats").checked = b.hats;
    for (const [id, v] of [["#b-tags", b.tags.join(" ")], ["#b-ending", b.ending]]) if (document.activeElement !== $(id)) $(id).value = v;
    shots();
  };
  const done = (r, said) => { dress(r); fill(); $("#b-note").textContent = r.note || ""; toast(said || "נשמר"); };
  const put = (b, said) => call("/api/brand", b).then(r => done(r, said)).catch(e => { toast(e.message, true); fill(); });
  const swap = async (k, f) => { toast("בודק את הקובץ…", false, true); try { done(await send(`/api/brand/file?kind=${k}&name=${encodeURIComponent(f.name)}`, f), "הוחלף"); } catch (e) { toast(e.message, true); } };
  $$("[data-row]", m).forEach(r => { const k = r.dataset.row; $("[data-swap]", r).onclick = () => pick(k === "anim" ? "video/*" : "image/*", false, f => swap(k, f[0])); dropZone(r, f => swap(k, f[0])); });
  $$("[data-reset]", m).forEach(x => x.onclick = () => put({ reset: x.dataset.reset ? [x.dataset.reset] : [] }, "חזר למקור"));
  $("[data-drop]", m).onclick = () => put({ drop: "anim" });
  $$("[data-hue]", m).forEach(x => x.onclick = () => put({ [x.dataset.hue]: x.dataset.c }));
  $$("[data-any]", m).forEach(x => x.onchange = () => put({ [x.dataset.any]: x.value }));
  $("#b-corner").onchange = e => put({ corner: e.target.checked });
  if ($("#b-hats")) $("#b-hats").onchange = e => put({ hats: e.target.checked });
  $("#b-side").onchange = e => put({ side: e.target.value });
  $("#b-tags").onchange = e => put({ tags: e.target.value });
  $("#b-ending").onchange = e => put({ ending: e.target.value });
  $("#b-skill").onclick = async e => {
    const x = e.currentTarget;
    x.disabled = true; toast("מכין את הקובץ…", false, true);
    try { await call("/api/brand/skill", {}); toast("הקובץ מוכן, ומסומן בתיקייה שנפתחה"); } catch (e) { toast(e.message, true); }
    x.disabled = false;
  };
  $$("#b-tags, #b-ending", m).forEach(x => x.onkeydown = e => { if (e.key === "Enter") x.blur(); });
  fill();
}
async function dictBox() {
  const draw = items => {
    const m = modal(`<h3>המילון שלי</h3><p class="help">מילים שתיקנת. המערכת מתקנת אותן לבד בסרטונים הבאים.</p>${items.length ? `<table>${items.map((x, i) => `<tr><td>${esc(x.wrong)}</td><td>←</td><td><b>${esc(x.right)}</b></td><td><button class="btn small ghost" data-i="${i}">מחק</button></td></tr>`).join("")}</table>` : `<p>עוד אין תיקונים. ברגע שתתקן מילה בכתוביות היא תופיע כאן.</p>`}`);
    $$("[data-i]", m).forEach(b => b.onclick = async () => draw((await call("/api/dict", { remove: items[+b.dataset.i].wrong })).items));
  };
  draw((await call("/api/dict")).items);
}
/* הערות לשיפור: כותבים מתי שנזכרים, בוחרים איפה התיקון יהיה, וכשצריך הכול יוצא בהודעה אחת. שום דבר לא נשלח מכאן לבד */
async function notesBox() {
  let N = await call("/api/notes"), to = Object.keys(N.where);
  const day = t => new Date(t * 1000).toLocaleDateString("he-IL", { day: "numeric", month: "numeric" });
  const flip = (w, k) => w.includes(k) ? w.filter(x => x !== k) : [...w, k];
  const picks = (w, x) => Object.entries(N.where).map(([k, t]) => `<button class="n-to${w.includes(k) ? " on" : ""}" data-k="${k}" aria-pressed="${w.includes(k)}" ${x && x.ok ? "disabled" : ""}>${x && (x.done || []).includes(k) ? "✓ " : ""}${t}</button>`).join("");
  const m = modal(`<h3>הערות לשיפור</h3><p class="help">כל דבר שכדאי לשפר, מתי שנזכרים. כשצריך, שולחים את הכול יחד.</p>
    <textarea class="n-in" id="n-text" rows="3" maxlength="2000" placeholder="מה כדאי לשפר?" aria-label="הערה חדשה"></textarea>
    <div class="n-row"><b>איפה לתקן?</b><span class="n-row" id="n-to"></span><button class="btn small navy" id="n-add">שמור הערה</button></div>
    <div id="n-out"></div><div id="n-list"></div>`);
  const go = make(`<button class="btn main"></button>`), text = $("#n-text"), draft = () => (S.note || "").trim();
  $(".foot", m).prepend(go);
  text.value = S.note || "";
  const act = async b => { try { N = await call("/api/notes", b); return N; } catch (e) { toast(e.message, true); } finally { draw(); } };
  const save = async () => { const r = await act({ add: draft(), where: to }); if (r) { S.note = text.value = ""; draw(); } return r; };
  const count = () => { const n = N.items.filter(x => !x.ok && !x.sent).length + (draft() ? 1 : 0); go.hidden = !n; go.textContent = n === 1 ? "לשלוח את ההערה לשיפור" : `לשלוח ${n} הערות לשיפור`; $("#n-add").disabled = !draft(); };
  const draw = () => {
    if (!$("#n-list")) return;
    $("#n-to").innerHTML = picks(to);
    $$("#n-to [data-k]").forEach(b => b.onclick = () => { to = flip(to, b.dataset.k); draw(); });
    $("#n-list").innerHTML = N.items.map(x => `<div class="n-one${x.ok ? " ok" : ""}" data-n="${x.n}"><textarea rows="1" maxlength="2000" aria-label="הערה ${x.n}" ${x.ok ? "readonly" : ""}>${esc(x.text)}</textarea>
      ${x.answer ? `<p class="say2">✓ ${esc(x.answer)}</p>` : ""}<div class="n-row">${picks(x.where, x)}<small class="grow">${x.ok ? "טופלה" : x.sent ? `נשלחה ב-${day(x.sent)}` : "מחכה לשליחה"}</small>${x.sent || x.ok ? `<button class="btn small ghost" data-again>לשלוח שוב</button>` : ""}<button class="btn small ghost" data-del>מחק</button></div></div>`).join("");
    $$("#n-list [data-n]").forEach(r => {
      const x = N.items.find(x => x.n === +r.dataset.n), again = $("[data-again]", r), del = $("[data-del]", r);
      $("textarea", r).onchange = e => act({ n: x.n, text: e.target.value });
      $$("[data-k]", r).forEach(b => b.onclick = () => act({ n: x.n, where: flip(x.where, b.dataset.k) }));
      if (again) again.onclick = () => act({ n: x.n, again: true });
      del.onclick = () => { if (del.dataset.sure) return act({ n: x.n, remove: true }); del.dataset.sure = 1; del.textContent = "בטוח? מחק"; };
    });
    count();
  };
  text.oninput = () => { S.note = text.value; count(); };
  $("#n-add").onclick = async () => { if (await save()) toast("ההערה נשמרה"); };
  go.onclick = async () => {
    if (draft() && !await save()) return;
    const r = await act({ send: true }), phone = navigator.share && matchMedia("(pointer: coarse)").matches;
    if (!r) return;
    $("#n-out").innerHTML = `<div class="n-sent"><p><b>${phone ? "ההודעה מוכנה." : "ההודעה הועתקה."}</b> ${r.link ? "אפשר לפתוח שיחה ב-Claude שבה הכול כבר כתוב, ורק לשלוח." : `נשאר להדביק אותה בשיחה עם Claude${phone ? "" : " (Ctrl+V)"} ולשלוח.`}</p>
      <textarea class="n-in" rows="5" readonly aria-label="ההודעה">${esc(r.message)}</textarea><div class="n-row">${r.link ? `<a class="btn small navy" href="${esc(r.link)}" target="_blank" rel="noopener">לפתוח ב-Claude</a>` : ""}<button class="btn small" id="n-copy">העתק שוב</button></div></div>`;
    $("#n-copy").onclick = () => copy(r.message, "ההודעה הועתקה");
    if (!phone) await copy(r.message, "ההודעה הועתקה");
    else if (!r.link) try { await navigator.share({ text: r.message }); } catch (e) { /* סגר את חלון השיתוף: ההודעה נשארת כאן */ }
  };
  draw();
}
async function approve() {
  await flush();
  const E = S.screen === "edit", T = E ? toCheck() : [], U = unseen(), n = S.data.state.making || 0, out = new Set();
  // רק תמונות שהוצגו כאן ולא הוצאו נכנסות לסרטון. תמונה שהגיעה בזמן שהחלון פתוח מחכה לפעם הבאה
  const run = async () => { closeModal(); const shown = U.filter(x => !out.has(x.id)).map(x => x.file); try { await flush(); await call(`/api/p/${S.pid}/approve`, { shown }); S.editing = false; await reload(); } catch (e) { toast(e.message, true); } };
  if (!T.length && !U.length && !n) return run();
  const m = modal(`${T.length ? `<h3>${T.length === 1 ? "נשאר מקום אחד" : "נשארו " + T.length + " מקומות"} שכדאי לבדוק בכתוביות</h3>${T.slice(0, U.length ? 3 : 6).map(l => `<p>”${esc(textOf(l))}“</p>`).join("")}` : ""}
    ${U.length ? `<h3>${U.length === 1 ? "תמונה אחת שעוד לא אישרת" : `${U.length} תמונות שעוד לא אישרת`}</h3><p class="help">לחיצה על תמונה שלא מתאימה מוציאה אותה, וברגע הזה פשוט יראו אותך מדבר.</p><div class="look">${U.map(x => { const f = fileOf(x); return `<button data-x="${x.id}">${f.kind === "video" ? `<video src="/m/${S.pid}/media/${f.view}" muted loop autoplay playsinline></video>` : `<img src="/m/${S.pid}/media/${f.view}" alt="">`}<span>${esc(sentenceAt(x))}</span></button>`; }).join("")}</div>` : ""}
    ${n ? `<p class="help">${n === 1 ? "עוד תמונה אחת" : `עוד ${n} תמונות`} בהכנה. אפשר לחכות, או להכין את הסרטון בלי ${n === 1 ? "התמונה הזאת" : "התמונות האלה"}.</p>` : ""}`);
  if (U.length > 2) $(".box", m).classList.add("wide");
  $$("[data-x]", m).forEach(b => b.onclick = () => { const id = b.dataset.x; out.has(id) ? out.delete(id) : out.add(id); b.classList.toggle("no", out.has(id)); });
  $(".foot", m).innerHTML = `<button class="btn main" id="yes">${T.length ? "לאשר בכל זאת" : "להכין את הסרטון"}</button><button class="btn navy" id="look">${T.length ? "לבדוק" : n && !U.length ? "לחכות" : "חזרה לתמונות"}</button>`;
  $("#look").onclick = () => { closeModal(); if (!E) { S.editing = true; editor(); } if (T.length) { tab("cap"); focusRow(T[0].id, 0); } else tab("pic"); };
  $("#yes").onclick = () => { for (const id of out) push({ op: "b_clear", id }); run(); };
}
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-do]");
  if (!b) return;
  const c = b.closest("[data-id]"), pid = c ? c.dataset.id : S.pid;
  try {
    switch (b.dataset.do) {
      case "home": await flush(); return go("");
      case "open": return go(pid);
      case "edit": {
        // סרטון ישן שקבצי העבודה שלו פונו: בונים אותם מחדש מהצילום, ואז נפתח העורך
        const b1 = S.state && S.state.projects.find(p => p.id === pid);
        if (b1 && b1.asleep) { await call(`/api/p/${pid}/wake`, {}); return go(pid, true); }
        if (S.pid === pid && S.data) { S.editing = true; return editor(); } return go(pid, true);
      }
      case "folder": return void await call(`/api/p/${pid}/open`, {});
      case "retry": await flush(); await call(`/api/p/${pid}/retry`, {}); if (S.pid) await reload(); return;
      case "hide": await call(`/api/p/${pid}/hide`, {}); toast("הוסר מהרשימה. הקבצים נשארו במקומם."); return poll();
      case "raw": return void await call("/api/open-raw", {});
      case "settings": return settingsBox();
      case "dict": return void await dictBox();
      case "notes": return void await notesBox();
      case "brand": return brandBox();
      case "close": return closeModal();
      case "undo": case "redo": return push({ op: b.dataset.do });
      case "approve": return void await approve();
    }
  } catch (x) { toast(x.message, true); }
});
if (/^#[\w-]{10,}$/.test(location.hash)) { S.pid = location.hash.slice(1); }
