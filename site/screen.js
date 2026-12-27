// What is different on the site. Every name that gets a new value here is a function of source/web/app.js, and all the rest of that screen stays as it is:
// the player is a canvas, files come from this device and go out by sharing or downloading, and a phone has its own small comforts.
import { ask, bring, on, started, tidy } from './page.js';
import { Player } from './player.js';

// ---------- files that come in ----------
const WRONG = {
  unreadable: 'הדפדפן הזה לא מצליח לפתוח את הסרטון. כדאי לנסות מהטלפון שבו הוא צולם, או מ-Chrome או Safari מעודכנים.',
  picture: 'הדפדפן הזה לא מצליח לפתוח את התמונה. כדאי לשמור אותה כ-JPG ולנסות שוב.',
  full: 'אין מספיק מקום פנוי במכשיר הזה. כדאי לפנות מקום ולנסות שוב.',
};
let copied = () => { }, coming = 0;
on('copied', x => copied(x));
send = async (url, file, onProgress) => {
  await started;
  copied = x => onProgress?.(x);
  const r = await ask('upload', { path: url, file }).catch(e => { if (e.message === 'full') shelf(WRONG.full); throw new Error(WRONG[e.message] ?? 'ההעלאה נכשלה'); });
  if (r.code !== 200) throw new Error(r.json?.error || 'ההעלאה נכשלה');
  return r.json;
};
uploadRaw = async files => {
  const bar = x => { const b = $('#upbar'); if (b) { b.hidden = x == null; $('i', b).style.width = 100 * (x ?? 0) + '%'; } };
  let last = null;
  coming++;
  for (const f of files) {
    bar(0);
    try {
      const r = await send(`/api/upload?name=${encodeURIComponent(f.name)}`, f, bar);
      last = r.id;
      if (r.same) toast('הסרטון הזה כבר כאן, עם כל התיקונים');
    } catch (e) { toast(e.message, true); }
  }
  coming--;
  bar(null);
  if (last) navigator.storage?.persist?.().catch(() => { });                  // a browser that is short of room will not clear this site first
  if (last && files.length === 1 && S.screen === 'home') { await poll(); go(last); } else if (last) { toast('התקבל. מתחיל לעבוד.'); poll(); }
};

// ---------- room on this device ----------
const KIND = { done: ['מוכן לפרסום', 'לפנות מקום', 'הצילום והסרטון המוכן יימחקו מהמכשיר הזה. הטקסטים, השער והתיקונים נשארים.'], open: ['עוד לא הסתיים', 'למחוק', 'יימחקו הצילום, הכתוביות והתיקונים. אי אפשר להחזיר אותם.'], old: ['נשארו הטקסטים והתיקונים', 'למחוק', 'יימחקו גם הטקסטים והתיקונים. אי אפשר להחזיר אותם.'] };
/** What each video takes, and a way to make room. why: what made it open by itself */
async function shelf(why = '') {
  const all = (await ask('shelf')).sort((a, b) => b.size - a.size), mb = n => `${Math.max(1, Math.round(n / 1e6))} מ"ב`;
  if (why && !all.length) return;
  const m = modal(`<h3>מקום במכשיר</h3><p>${why || (all.length ? `הסרטונים שכאן תופסים ${mb(all.reduce((n, p) => n + p.size, 0))}.` : 'עוד אין כאן סרטונים.')}</p><p class="help">עשרת הסרטונים המוכנים האחרונים נשמרים בשלמותם. מהישנים יותר נשארים הטקסטים, השער והתיקונים. סרטון שלא הסתיים לא נמחק לבד אף פעם.</p>
    ${all.map(p => `<p class="back" data-p="${p.id}"><span class="grow"><b>${esc(p.name)}</b><small>${KIND[p.kind][0]} · ${mb(p.size)}</small></span><button class="btn small">${KIND[p.kind][1]}</button></p>`).join('')}`);
  for (const p of all) {
    const r = $(`[data-p="${p.id}"]`, m), b = $('button', r);
    b.onclick = async () => {
      if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = 'כן, למחוק'; b.classList.add('navy'); $('small', r).textContent = KIND[p.kind][2]; return; }
      b.disabled = true;
      await ask('clear', { id: p.id }).catch(e => toast(e.message, true));
      S.homeKey = null;
      await poll();
      shelf();
    };
  }
}
{
  const was = settingsBox;
  settingsBox = () => {
    was();
    for (const [t, d, b, fn] of [['מקום במכשיר', 'כמה תופס כל סרטון, ומה אפשר לפנות', 'להראות', () => shelf()], ['ניהול', 'לוגו, צבעים, האשטגים ותיקוני מילים לכל המכשירים', 'לפתוח', manage]]) {
      const r = make(`<p class="back"><span class="grow">${t}<small>${d}</small></span><button class="btn small">${b}</button></p>`);
      $('button', r).onclick = fn;
      $('#modal .foot').before(r);
    }
  };
}
const manage = () => import('./manage.js').then(m => m.manage()).catch(e => toast(e.message, true));
{
  const was = brandBox;
  brandBox = () => {
    was();
    const r = make('<p class="back" id="b-own"><span class="grow">יש כאן שינויים שחלים רק במכשיר הזה</span><button class="btn small">לחזור למה שאצל כולם</button><button class="btn small navy">לשמור לכולם</button></p>'), [back, all] = r.querySelectorAll('button');
    r.hidden = !S.brand.own;
    back.onclick = async () => { await ask('follow'); dress(await call('/api/brand', {})); brandBox(); };
    all.onclick = manage;
    $('#b-note').after(r);
  };
}
{ const was = card; card = p => p.asleep ? was(p).replace('>מוכן לפרסום<', '>נשארו הטקסטים<') : was(p); }
/* Safari, and every browser of an iPhone, clears what a site keeps when nobody opened it for a week */
const FORGETS = /iPhone|iPad|Macintosh.*Version\//.test(navigator.userAgent) ? 'הדפדפן באייפון ובמק מוחק את מה שכאן אחרי שבוע בלי כניסה לאתר.' : '';
{
  const was = notesBox;
  notesBox = async () => {
    await was();
    if (FORGETS) $('#modal .foot').before(make(`<p class="help">${FORGETS} כדאי לשלוח את ההערות לפני כן.</p>`));
  };
}
{
  const was = failed;
  failed = s => {
    was(s);
    if (!/מקום/.test(s.error)) return;
    const b = make('<button class="btn">לפנות מקום</button>');
    b.onclick = () => shelf();
    $('.center').append(b);
  };
}

// ---------- the work goes on only while the page is open and the screen is on ----------
let lock = null;
function awake() {
  const busy = coming || S.state?.projects.some(p => /^(working|rendering|queued)$/.test(p.status));
  if (!busy) { lock?.then(l => l.release()).catch(() => { }); lock = null; } else if (!lock && !document.hidden) {
    const mine = lock = navigator.wakeLock?.request('screen') ?? null, gone = () => { if (lock === mine) lock = null; };
    mine?.then(l => l.addEventListener('release', gone), gone);                // no: an old phone, or a battery that is almost empty
  }
}
setInterval(() => { awake(); enter(); }, 1500);
addEventListener('beforeunload', e => { if (coming || S.state?.projects.some(p => /^(working|rendering)$/.test(p.status))) e.preventDefault(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) player?.again(); else if (S.pid && Q.list.length) pump(); awake(); });
on('brief', b => {
  const P = S.state?.projects ?? [], k = P.findIndex(p => p.id === b.id);
  if (k < 0) return;
  P[k] = b;
  if (S.screen === 'wait' && S.pid === b.id && S.data?.state.status === b.status) progress(b);
  else if (S.screen === 'home') home();
});
offline = off => {
  if (S.online === !off) return;
  S.online = !off;
  if (!off) return closeModal();
  modal('<h3>העורך נעצר</h3><p>כל מה ששמרת נשאר. טעינה מחדש של העמוד מחזירה אותו.</p><div class="foot"><button class="btn main" id="again">לטעון מחדש</button></div>', true);
  $('#again').onclick = () => location.reload();
};

// ---------- the back button of a phone: it closes a window, then the large picture, then returns to the list. Only from the list it leaves the site ----------
const kept = history.replaceState.bind(history), levels = () => !!S.pid + !!$('.edit.large') + !$('#modal').hidden;
history.replaceState = (s, t, u) => kept(s ?? history.state, t, u);            // app.js writes only the address there
let steps = history.state?.steps ?? 0;                                         // our own entries in the browser's history, one for each level. A browser counts only those that follow a touch
const enter = () => { if (navigator.userActivation?.hasBeenActive !== false) while (steps < levels()) history.pushState({ steps: ++steps }, '', location.hash || '#'); };
addEventListener('click', () => setTimeout(enter, 60), true);
addEventListener('popstate', async e => {
  const was = steps;
  steps = e.state?.steps ?? 0;
  if (steps >= was) return;
  if (!$('#modal').hidden) $('#modal').click(); else if ($('.edit.large')) $('.edit').classList.remove('large');
  else if (S.pid) { await flush(); go(''); } else history.back();
});

// ---------- fields that grow with what is written in them. Safari does it by itself only lately ----------
if (!CSS.supports('field-sizing: content')) {
  const grow = t => { if (!t.offsetWidth) return; t.style.height = 0; t.style.height = t.scrollHeight + t.offsetHeight - t.clientHeight + 'px'; };
  const sizes = new ResizeObserver(list => list.forEach(e => grow(e.target))), F = '.mom textarea, .n-one textarea, .txts textarea', was = refresh;
  new MutationObserver(list => { for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1) n.querySelectorAll('textarea').forEach(t => t.matches(F) && sizes.observe(t)); }).observe(document.body, { childList: true, subtree: true });
  addEventListener('input', e => { if (e.target.matches?.(F)) grow(e.target); }, true);
  refresh = (...a) => { was(...a); $$(F).forEach(grow); };
}

// ---------- the logo in the header, and pictures whose place is measured before they are on the page ----------
dress = b => {
  const own = $('#b-own');
  if (b && own) own.hidden = !b.own;
  if (!b || S.brand && S.brand.v === b.v && S.brand.own === b.own) return;
  S.brand = b;
  for (const k in b.css) document.documentElement.style.setProperty(k, b.css[k]);
  $$('#top .logo').forEach(i => bring(crest('nogea')).then(u => { i.src = u; }, () => { }));
};
{ const was = momCard; momCard = (...a) => { const n = was(...a); tidy(n); return n; }; }
{ const was = sample; sample = (b, k, url) => was(b, k, () => bring(url)); }
{
  const was = home;
  home = () => {
    was();
    const l = $('#low');
    l.textContent = l.textContent.replace('בדיסק', 'במכשיר');
    if (!$('#fine')) $('#list').after(make('<p id="fine">הסרטונים נשארים במכשיר הזה. <a href="credits/" target="_blank" rel="noopener">קרדיטים ורישיונות</a></p>'));
  };
}
find = () => { };                                                         // melodies from Drive: only in the computer program

// ---------- the player: paint() of the finished video on a canvas, and the sound of the cut with the melody already in it ----------
let player = null;
const get = { clips: () => ask('clips', { id: S.pid }), shot: key => ask('shot', { key }), file: path => ask('file', { path }), anim: () => ask('anim') };
{
  const was = header;
  header = html => { if (S.screen !== 'edit') { player?.close(); player = null; } was(html); };
}
{
  const was = editor;
  editor = () => {
    player?.close(); player = null; S.sound = ''; S.pvScene = null;
    was();
    const phone = $('#phone'), large = make('<button id="large" title="הגדלה">⤢</button>');
    large.onclick = () => $('.edit').classList.toggle('large');
    $('.ctl').append(large);
    player = new Player($('#pic'), get, () => { if (S.screen === 'edit') draw(); });
    new ResizeObserver(() => player?.size(phone.clientWidth * Math.min(2, devicePixelRatio))).observe(phone);
    draw();
  };
}
loadPreview = () => {
  const T = S.data.timeline, b = T.bed, waits = b && !b.file && !b.err, key = T.preview && JSON.stringify([S.pid, T.preview, b?.file && [b.file, b.gain]]);
  if (key && key !== S.sound && !(waits && S.pv)) { S.sound = key; swap(key, T, S.data.scene, b?.file ? b : null).catch(e => { S.sound = ''; console.warn(String(e)); }); }
  $('#seek').max = (S.pv || T).total;
  $('#upd').hidden = !S.pv || S.pv.sig === T.sig;
  const w = $('#pvwait');
  w.hidden = !!S.pv;
  if (!S.pv) w.textContent = live().length ? 'מכין תצוגה…' : 'כל הכתוביות הוצאו';
};
let silent = 0;                                                                // how many times in a row the sound did not load
/** Another sound under the same place in the talk */
async function swap(key, T, scene, bed) {
  const url = URL.createObjectURL(await ask('sound', { id: S.pid, file: T.preview, bed: bed?.file, gain: bed?.gain }));
  if (S.sound !== key || S.screen !== 'edit') return URL.revokeObjectURL(url);
  const was = S.pv, at = V.currentTime, off = was ? at - (was.cap[S.capId] || [at])[0] : 0, playing = was && !V.paused, c = was && T.cap[S.capId], old = V.src;
  S.pv = T; S.pvScene = scene;
  V.src = url;
  V.onerror = () => { if (S.sound === key && silent++ < 4) { S.sound = ''; setTimeout(() => S.screen === 'edit' && loadPreview(), 300 * silent); } };
  V.oncanplay = () => { silent = 0; };
  if (old) URL.revokeObjectURL(old);
  V.currentTime = clamp(c ? c[0] + Math.max(0, off) : at, 0, T.total);
  if (S.hear && bed && S.tab === 'mus') { S.hear = false; V.currentTime = 0; V.play().catch(() => { }); } else if (playing) V.play().catch(() => { });
  loadPreview();
  draw();
}
closing = ending = loadBed = bedSync = () => { };
/** What a drawn caption says, from its key */
const told = new Map(), plain = words => words.map(w => w.t + (w.h ? '*' : '')).join(' ');
const says = key => { if (!told.has(key)) { const [, what, words] = JSON.parse(key); told.set(key, what === 'caption' ? plain(words) : null); } return told.get(key); };
/* app.js calls it whenever something moves. While a word is being changed, the caption of the page shows it at once, until the drawn one is ready */
roll = (t, T) => {
  const scene = T.sig === S.data.timeline.sig ? S.data.scene : S.pvScene, l = S.capId && line(S.capId), now = l && plain(l.words);
  if (!player || !scene) return;
  let same = !l;
  player.show(scene, t, !V.paused, key => { const s = says(key); if (s === null) return false; if (s !== now) return true; same ||= player.shots.has(key); return false; });
  $('#capbox').style.opacity = same && player.clips ? 0 : 1;
};

// ---------- a caption on a phone: its keyboard has no key at the start of a line, and Enter does not always arrive as a key ----------
{
  const was = capRow;
  capRow = l => {
    const n = was(l), ta = n.ta, id = l.id, press = key => keys({ key, preventDefault() { }, stopPropagation() { } }, ta, id);
    ta.addEventListener('beforeinput', e => {
      if (/^insert(LineBreak|Paragraph)$/.test(e.inputType)) { e.preventDefault(); ta.isConnected && press('Enter'); }
      else if (e.inputType === 'deleteContentBackward' && !ta.selectionStart && !ta.selectionEnd) { e.preventDefault(); press('Backspace'); }
    });
    const two = make('<span class="two"><button data-k="Enter">⏎ לחלק כאן</button><button data-k="Backspace">⌫ לחבר</button></span>');
    for (const b of two.children) {
      b.onmousedown = e => e.preventDefault();
      b.onclick = () => { if (b.dataset.k === 'Backspace') ta.setSelectionRange(0, 0); press(b.dataset.k); };
    }
    n.append(two);
    return n;
  };
}
// The part of the page that the keyboard leaves
const screenful = () => {
  const v = visualViewport, tall = v.height * v.scale;
  document.documentElement.style.setProperty('--h', Math.round(tall) + 'px');
  document.body.classList.toggle('typing', tall < 0.75 * (screenful.most = Math.max(screenful.most ?? 0, tall)) && /^(TEXTAREA|INPUT)$/.test(document.activeElement?.tagName));
  if (scrollY) scrollTo(0, 0);
};
visualViewport?.addEventListener('resize', screenful);
addEventListener('orientationchange', () => { screenful.most = 0; });

// ---------- the finished video ----------
const COPY = `<button class="btn" data-copy="instagram">העתק תיאור לאינסטגרם ולפייסבוק</button><button class="btn" data-copy="tiktok">העתק תיאור לטיקטוק</button>
    <button class="btn" data-copy="youtube">העתק כותרת ליוטיוב שורטס</button><button class="btn" data-copy="whatsapp">העתק הודעה לוואטסאפ</button>`;
const copies = t => $$('[data-copy]').forEach(b => { b.onclick = () => copy(t[b.dataset.copy] || ''); });
/** An old video: only what is small stays on the device */
function remains(pid, s, t, r) {
  $('#main').innerHTML = `<div class="done"><img class="show" src="/out/${pid}/cover?r=${r}" alt=""><div class="r"><h2>הטקסטים והשער נשארו</h2>
    <p>${S.data.here ? 'הצילום כאן, ואפשר לתקן ולהכין את הסרטון שוב.' : 'הסרטון עצמו כבר לא שמור במכשיר הזה. כדי להכין אותו שוב, בוחרים את אותו צילום במסך הראשי.'}</p>
    <div class="btns">${S.data.here ? '<button class="btn main" data-do="edit">לתקן ולהכין שוב</button>' : ''}${COPY}</div></div></div>`;
  copies(t);
}
finished = async () => {
  S.screen = 'done';
  const pid = S.pid, s = S.data.state, t = S.data.doc.texts, c = s.check || {}, r = s.rendered || 0;
  call(`/api/p/${pid}/seen`, {}).catch(() => { });
  header(`<h1 class="grow">${esc(s.name)}</h1><button class="btn" data-do="home">לכל הסרטונים</button>`);
  if (s.asleep) return remains(pid, s, t, r);
  $('#main').innerHTML = `<div class="done"><video controls playsinline preload="metadata" poster="/out/${pid}/cover?r=${r}" src="/out/${pid}/video?r=${r}"></video><div class="r">
    <h2>${s.dirty ? 'יש שינויים שעוד לא בסרטון' : 'מוכן לפרסום'}</h2><p>${c.duration ? `${Math.round(c.duration)} שניות · ${c.mb} מ"ב · מתאים לאינסטגרם, טיקטוק, פייסבוק, שורטס ווואטסאפ` : ''}</p>
    ${s.old_look && !s.dirty ? '<p class="say2">הלוגו או הצבעים השתנו אחרי שהסרטון הזה הוכן. <button class="btn small" data-do="approve">הכן שוב עם החדשים</button></p>' : ''}
    <div class="btns">${s.dirty ? '<button class="btn main" data-do="approve">הכן את הסרטון מחדש</button>' : ''}<button class="btn ${s.dirty ? '' : 'main'}" id="d-share" hidden>לשתף או לשמור את הסרטון</button><a class="btn navy" id="d-save">להוריד את הסרטון</a><a class="btn" id="d-cover">להוריד את תמונת השער</a>
    ${COPY}<button class="btn" data-do="edit">רוצה לתקן משהו</button></div><p class="help">כדאי לשמור את הסרטון בטלפון או במחשב. ${FORGETS || 'הדפדפן עלול לפנות מקום ולמחוק את מה שכאן.'}</p></div></div>`;
  copies(t);
  const name = s.name.replace(/[\\/:*?"<>|\n]+/g, ' ').trim().slice(0, 80) || 'נוגע בפרשה';
  const [video, cover] = await Promise.all(['video', 'cover'].map(k => ask('api', { path: `/out/${pid}/${k}?r=${r}` }).then(q => q.blob ?? Promise.reject(new Error(k)))));          // the file on the disk itself, and not a copy in memory
  if (S.screen !== 'done' || S.pid !== pid) return;
  const film = new File([video], name + '.mp4', { type: 'video/mp4' }), share = $('#d-share');
  for (const [id, b, end] of [['#d-save', film, '.mp4'], ['#d-cover', cover, '.jpg']]) Object.assign($(id), { href: URL.createObjectURL(b), download: name + end });
  if (navigator.canShare?.({ files: [film] }) && matchMedia('(pointer: coarse)').matches) {
    share.hidden = false;
    share.onclick = () => navigator.share({ files: [film] }).catch(e => { if (e.name !== 'AbortError') toast('השיתוף לא נפתח. אפשר להוריד את הסרטון.', true); });
  } else $('#d-save').classList.replace('navy', s.dirty ? 'navy' : 'main');
};
