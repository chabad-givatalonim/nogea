// The page. The screen itself is source/web/app.js, as in the computer program. Here is what stands between it and a browser:
// its requests are answered by the engine's worker on this device and not by a server, and some of its words are fitted to a phone.
import { connect } from './connect.js';

const HERE = new URL('../', import.meta.url).href, $ = s => document.querySelector(s);
const OURS = /^\/(api|m|out|logo|lib|tune)\b/, WHOLE = 57e6;                 // bytes of the first visit

// ---------- the words. The left side is the computer's, exactly as app.js has it (tests/static.mjs checks that it is still there) ----------
export const SAY = [
  ['נוגע בפרשה – עורך הסרטונים', 'נוגע בפרשה'],
  ['גרור לכאן צילום מהטלפון', 'לבחירת סרטון'],
  [/או לחץ כאן לבחירת קובץ\. אפשר גם פשוט להעתיק לתיקייה "[^"]*"/g, 'לוחצים כאן ובוחרים את הצילום. הוא נשאר במכשיר הזה', 'או לחץ כאן לבחירת קובץ. אפשר גם פשוט להעתיק לתיקייה'],
  ['שמים צילום', 'בוחרים סרטון'],
  ['אפשר להמשיך לעבוד במחשב. המערכת ממשיכה גם אם סוגרים את החלון.', 'כדאי להשאיר את העמוד פתוח עד הסוף. המסך לא ייכבה בינתיים.'],
  ['כל שינוי נשמר מיד ונכנס לכל הסרטונים הבאים.', 'כל שינוי נשמר מיד, במכשיר הזה בלבד, ונכנס לכל הסרטונים הבאים.'],
  ['מילים שתיקנת. המערכת מתקנת אותן לבד', 'מילים שתיקנת במכשיר הזה. המערכת מתקנת אותן לבד'],
  ['מאשר, להכין סרטון', 'להכין סרטון'],
  ['אפשר להמשיך לעבוד, ', 'אפשר להמשיך לעבוד כאן, '],
  ['מסרטונים קודמים: ', 'תמונות מוכנות: '],
  [/לא יצאה תמונה מספיק טובה \(השירותים החינמיים עמוסים עכשיו\)/g, 'השירותים החינמיים שמציירים עמוסים עכשיו. אפשר לנסות שוב מאוחר יותר', 'לא יצאה תמונה מספיק טובה'],
  ['להכין לבד תמונות וקטעים<small>בשירותים חינמיים באינטרנט. נשלח תיאור של התמונה, ועם חשבון גם משפטי הכתוביות. הצילום והקול שלך לא יוצאים מהמחשב</small>',
    'להכין לבד תמונות<small>תמונות מוכנות של האתר, או חדשות שמצוירות בשירותים חינמיים באינטרנט. נשלח לשם רק התיאור של התמונה. הצילום, הקול והכתוביות לא יוצאים מהמכשיר הזה</small>'],
  ['גרור לכאן את כל התמונות והסרטונים יחד', 'להוסיף תמונות וסרטונים, כמה שרוצים יחד'],
  ['יש לך תמונות או סרטונים משלך? גרור לכאן', 'להוסיף תמונות או סרטונים שלך'],
  ['גרור לכאן<br>תמונה או סרטון', 'להוסיף<br>תמונה או סרטון'],
  ['גרור לכאן מנגינה מהמחשב', 'להוסיף מנגינה'],
  ['או לחץ לבחירת קובץ. היא נשמרת גם לסרטונים הבאים', 'קובץ מהמכשיר הזה. הוא נשמר גם לסרטונים הבאים'],
  [/התיקייה "[^"]*" עוד ריקה\./g, 'עוד אין כאן מנגינות.', 'התיקייה "${esc(M.folder)}" עוד ריקה.'],
  ['אלה הקלטות של אמנים, והרשתות עלולות לזהות חלק מהן ולהשתיק את הסרטון.', 'הקלטה של אמן? הרשתות עלולות לזהות אותה ולהשתיק את הסרטון.'],
  ['תמונה אחרת מהמחשב', 'תמונה אחרת מהמכשיר'],
  ['לחיצה על מילה בשער מדגישה אותה בזהב', 'השער הוא גם התמונה הראשונה בסרטון, כדי שיראו אותו ברשתות. לחיצה על מילה בשער מדגישה אותה בזהב'],
  ['המקום בדיסק', 'המקום במכשיר', ''], ['מקום בדיסק', 'מקום במכשיר', ''],          // these two are the engine's, when it could not finish
];

// ---------- pictures and sounds with an address of the worker. Nothing with such an address may go out to the network ----------
const ready = new Map(), asked = new Map();
export function bring(address) {
  if (!asked.has(address)) asked.set(address, ask('api', { path: address }).then(r => {
    if (!r.blob) throw new Error(address);
    const url = URL.createObjectURL(r.blob);
    ready.set(address, url);
    if (ready.size > 120) { const [old, was] = ready.entries().next().value; ready.delete(old); asked.delete(old); URL.revokeObjectURL(was); }
    return url;
  }).catch(e => { asked.delete(address); throw e; }));
  return asked.get(address);
}
const inner = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
function fit(html) {
  html = String(html);
  for (const [a, b] of SAY) html = html.replaceAll(a, b);
  return html.replace(/<video class="base" id="vid"[^>]*><\/video>/, '<canvas id="pic"></canvas><audio id="vid" preload="auto"></audio>')
    .replace(/ (src|poster)="(\/(?:m|out|logo|lib|tune)\b[^"]*)"/g, (_, k, a) => ready.has(a) ? ` ${k}="${ready.get(a)}"` : ` data-${k}="${a}"`)
    .replace(/background-image:url\('(\/(?:m|lib)\/[^']*)'\)/g, (_, a) => ready.has(a) ? `background-image:url('${ready.get(a)}')` : `--pic:'${a}'`);
}
Object.defineProperty(Element.prototype, 'innerHTML', { ...inner, set(html) { inner.set.call(this, fit(html)); } });

/** Puts in what an element waits for */
export function tidy(root) {
  for (const el of [root, ...root.querySelectorAll?.('*') ?? []]) {
    if (!el.dataset) continue;
    for (const k of ['src', 'poster']) if (el.dataset[k]) { const a = el.dataset[k]; delete el.dataset[k]; bring(a).then(u => { el[k] = u; }, () => el.dispatchEvent(new Event('error'))); }
    const css = el.style, a = css?.getPropertyValue('--pic').replace(/^\s*['"]|['"]\s*$/g, '') || (/^url\(["']?(\/(?:m|lib)\/[^"')]*)/.exec(css?.backgroundImage) ?? [])[1];
    if (!a) continue;
    css.removeProperty('--pic');
    if (OURS.test(css.backgroundImage.slice(5))) css.backgroundImage = 'none';
    el.dataset.pic = a;
    bring(a).then(u => { if (el.dataset.pic === a) css.backgroundImage = `url('${u}')`; }, () => { });
  }
}
new MutationObserver(list => { for (const m of list) if (m.type === 'attributes') tidy({ querySelectorAll: () => [m.target] }); else m.addedNodes.forEach(n => n.nodeType === 1 && tidy(n)); })
  .observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['style'] });

const net = window.fetch.bind(window);
window.fetch = async (what, how) => {
  if (typeof what !== 'string' || !OURS.test(what)) return net(what, how);
  await started.catch(() => new Promise(() => { }));                         // it did not load: the page already says so
  const r = await ask('api', { path: what, method: how?.method, body: how?.body });
  return { ok: r.code === 200, status: r.code, json: async () => r.json, blob: async () => r.blob };
};

// ---------- the engine ----------
const hear = {};
export const on = (what, fn) => { hear[what] = fn; };
const worker = new Worker(new URL('worker.js', import.meta.url), { type: 'module' });
export const ask = connect(worker, (what, v) => hear[what]?.(v));
document.addEventListener('visibilitychange', () => ask('away', { off: document.hidden }));
let begin, broken;
export const started = new Promise((ok, no) => { begin = ok; broken = no; });
const lamp = navigator.wakeLock?.request('screen').catch(() => null);         // the first visit takes a minute or two, and a phone that goes dark stops it. Afterwards screen.js decides
started.catch(() => { }).finally(() => lamp?.then(l => l?.release()));

const bar = share => { const b = $('#load .bar i'); if (b) b.style.width = Math.round(100 * share) + '%'; };
function sorry(title, text, again) {
  const m = $('#main');
  m.innerHTML = `<div class="center"><h2>${title}</h2><p>${text}</p>${again ? '<button class="btn main" id="again">לנסות שוב</button>' : ''}</div>`;
  if (again) $('#again').onclick = () => location.reload();
}
/** What an old browser lacks. Without these nothing here can work */
async function able() {
  if (!self.VideoDecoder || !self.VideoEncoder || !self.OffscreenCanvas || !self.WebAssembly || !self.DecompressionStream || !navigator.storage?.getDirectory) return false;
  for (const codec of ['avc1.640028', 'avc1.4d0028', 'avc1.42e028']) if ((await VideoEncoder.isConfigSupported({ codec, width: 1080, height: 1920, bitrate: 5e6, framerate: 30 }).catch(() => null))?.supported) return true;
  return false;
}
async function script(path) {
  await new Promise((ok, no) => { const s = Object.assign(document.createElement('script'), { src: HERE + path, onload: ok, onerror: () => no(new Error(path)) }); document.head.append(s); });
}
(async () => {
  let early = null, picked = () => { };                                        // a clip may be chosen at once, before everything is here
  $('#drop').onclick = () => {
    const i = Object.assign(document.createElement('input'), { type: 'file', accept: 'video/*', multiple: true, hidden: true });
    document.body.append(i);                                                   // in the page, or a phone may forget it before the person has chosen
    i.onchange = () => { i.remove(); if (!i.files.length) return; early = [...i.files]; const p = $('#load p'); if (p) p.textContent = 'הסרטון נבחר. העבודה מתחילה מיד כשהעורך מוכן.'; picked(); };
    i.click();
  };
  if (!await able()) return sorry('הדפדפן הזה ישן מדי', 'כדי לערוך כאן סרטונים צריך דפדפן עדכני: Safari באייפון עם iOS 17 ומעלה, או Chrome באנדרואיד ובמחשב. כדאי לעדכן, או לפתוח את העמוד במכשיר אחר.');
  let seen = 0;
  on('load', n => { seen = Math.max(seen, n); bar(Math.min(0.99, seen / WHOLE)); const l = $('#load'); if (l) l.hidden = false; });
  const css = net(HERE + 'source/engine/web/stage.css').then(r => r.text());
  const engine = ask('start', { role: 'site', most: matchMedia('(pointer: coarse)').matches ? 46 : 60 });       // MB of a finished video. Chrome on Android shares no file of more than 50
  engine.catch(broken);
  document.head.append(Object.assign(document.createElement('style'), { textContent: (await css).replaceAll('url("/fonts/', `url("${HERE}source/assets/fonts/`) }));
  await script('source/engine/web/stage.js');
  await script('source/web/app.js');
  await import('./screen.js');
  await engine;
  begin();
  picked = () => { if (early) uploadRaw(early.splice(0)); early = null; };
  setTimeout(picked, 300);                                                     // after the list is on the screen
  if (!early) ask('ahead').catch(() => { });
})().catch(e => {
  console.error(String(e?.stack ?? e));
  if (e?.message === 'open') sorry('העורך כבר פתוח', 'הוא פתוח בלשונית אחרת במכשיר הזה. אפשר להמשיך שם, או לסגור אותה ולנסות שוב.', true);
  else sorry('העורך לא נטען עד הסוף', 'כדאי לבדוק את החיבור לאינטרנט ולנסות שוב. מה שכבר ערכת שמור.', true);
});
