// "ניהול": the logo, the details and the corrections of words that hold for every device. They are kept in the repository of this site (settings.json and
// the folder settings) and written there through GitHub's own address. This is the only place that talks to another site, and only when this window is open.
// The key stays in this browser.
import { ask } from './page.js';

const [, owner, repo] = /^([\w-]+)\.github\.io\/([\w.-]+)/.exec(location.host + location.pathname) ?? ['', 'chabad-givatalonim', 'nogea'];
const HUB = `https://api.github.com/repos/${owner}/${repo}/`, KEY = 'nogea-key', FILE = 'settings.json';
const FORM = 'https://github.com/settings/personal-access-tokens/new?' + Object.entries({ name: 'nogea', description: 'ניהול העורך נוגע בפרשה', target_name: owner, expires_in: 'none', contents: 'write' }).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
const NAMES = { nogea: 'הלוגו הראשי', chabad: 'הלוגו השני', anim: 'הלוגו המונפש', hi: 'צבע ההדגשה', box: 'הרקע של הכתובית', corner: 'הלוגו בפינה', side: 'הצד של הלוגו', tags: 'האשטגים', ending: 'השורה בסוף התיאור', hats: 'כיסוי ראש בתמונות' };
const CANNOT = 'המפתח הזה לא יכול לשמור כאן. כדאי להכין מפתח חדש, ולסמן בו את nogea כמו בציור.', MOVED = 'ההגדרות השתנו בינתיים ממכשיר אחר. כדאי לפתוח את "ניהול" שוב.';
const SAYS = { 401: 'המפתח לא התקבל. כדאי להעתיק אותו שוב, מההתחלה ועד הסוף.', 403: CANNOT, 404: CANNOT, 409: MOVED, 422: MOVED };

// ---------- GitHub ----------
async function hub(path, { method = 'GET', body, raw } = {}) {
  const key = localStorage.getItem(KEY), headers = { accept: raw ? 'application/vnd.github.raw+json' : 'application/vnd.github+json' };
  if (key) headers.authorization = `Bearer ${key}`;
  if (body) headers['content-type'] = 'application/json';
  const r = await fetch(HUB + path, { method, headers, cache: 'no-store', body: body && JSON.stringify(body) }).catch(() => { throw new Error('אין כרגע חיבור ל-GitHub. כדאי לבדוק את האינטרנט ולנסות שוב.'); });
  if (r.ok) return raw ? r.blob() : r.json();
  throw Object.assign(new Error(SAYS[r.status] ?? 'GitHub לא ענה. כדאי לנסות שוב בעוד רגע.'), { status: r.status });
}
const missing = other => e => { if (e.status === 404) return other; throw e; };
/** The settings of everybody, now or in an earlier version. sha: what a change has to name, so that two devices do not write over each other */
async function settings(ref = 'main') {
  const r = await hub(`contents/${FILE}?ref=${ref}`).catch(missing(null)), S = r ? JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(r.content.replace(/\s/g, '')), c => c.charCodeAt(0)))) : {};
  return { sha: r?.sha, brand: S.brand ?? {}, words: S.words ?? [] };
}
const base64 = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1]); r.onerror = no; r.readAsDataURL(blob); });
const put = async (path, blob, message, sha) => hub(`contents/${path}`, { method: 'PUT', body: { message, sha, branch: 'main', content: await base64(blob) } });
/** First the logo files and then the settings that name them, so that the site is whole at every moment. Old logos stay: an earlier version may come back */
async function save({ brand, words, sha }, files, message) {
  const there = new Set((await hub('contents/settings?ref=main').catch(missing([]))).map(f => f.name));
  for (const [name, blob] of Object.entries(files)) if (!there.has(name)) await put(`settings/${name}`, blob, message);
  const text = JSON.stringify({ at: Math.round(Date.now() / 1000), brand, words }, null, 1) + '\n';
  await put(FILE, new Blob([text]), message, sha);
  await ask('adopt', { text, files });
  dress(await call('/api/brand', {}));
  S.homeKey = null;
}
const logos = brand => Object.values(brand).flatMap(v => Object.values(Object(v))).filter(v => /^(nogea|disc|chabad|chabad_cover|anim)-\w+\.(png|mp4)$/.test(v));

// ---------- the window ----------
const DRAWING = `<div class="gh" dir="ltr" role="img" aria-label="Repository access: Only select repositories, nogea"><b>Repository access</b><span>Public repositories</span><span>All repositories</span><span class="on">Only select repositories</span>
  <i data-n="1"></i><em>Select repositories ▾</em><i data-n="2"></i><em class="pick">☑ ${owner}/<b>${repo}</b></em><i data-n="3"></i></div>`;
function connect(why = '') {
  const m = modal(`<h3>ניהול</h3><p>כאן קובעים לוגו, צבעים, האשטגים ותיקוני מילים לכל המכשירים יחד.</p><p class="help">כדי לשמור לכולם צריך מפתח אישי מ-GitHub, פעם אחת בכל דפדפן. הוא נשאר רק בדפדפן הזה.</p>
    <ol class="how"><li>פותחים את הטופס. כמעט הכול כבר מלא בו.<br><a class="btn small navy" href="${FORM}" target="_blank" rel="noopener">לפתוח את הטופס</a></li>
    <li>יורדים אל <b dir="ltr">Repository access</b> ובוחרים לפי הסדר שבציור:${DRAWING}</li>
    <li>למטה לוחצים <b dir="ltr">Generate token</b>, ושוב בחלון שנפתח, ומעתיקים את המפתח שמופיע.</li>
    <li>מדביקים אותו כאן:<span class="n-row"><input type="password" id="g-key" dir="ltr" placeholder="github_pat_…" autocomplete="off" spellcheck="false" aria-label="המפתח"><button class="btn navy" id="g-ok">לחבר</button></span></li></ol><p class="say2" id="g-why">${why}</p>`);
  const b = $('#g-ok', m), i = $('#g-key', m);
  i.onkeydown = e => { if (e.key === 'Enter') b.click(); };
  b.onclick = async () => {
    if (!i.value.trim()) return i.focus();
    b.disabled = true; $('#g-why', m).textContent = 'בודק…';
    localStorage.setItem(KEY, i.value.trim());
    try {
      await hub('git/blobs', { method: 'POST', body: { content: 'nogea', encoding: 'utf-8' } });          // may this key write here? A line of text that no file and no version points to
      toast('מחובר');
      manage();
    } catch (e) { localStorage.removeItem(KEY); b.disabled = false; $('#g-why', m).textContent = e.message; }
  };
}
const when = t => new Date(t).toLocaleString('he-IL', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' });

export async function manage() {
  if (!localStorage.getItem(KEY)) return connect();
  modal('<h3>ניהול</h3><p><i class="spin"></i></p>');
  let now, log, here, mine;
  try {
    [now, log, here, mine] = await Promise.all([settings(), hub(`commits?path=${FILE}&per_page=15`), ask('own'), call('/api/dict')]);
  } catch (e) {
    if (e.status === 401) { localStorage.removeItem(KEY); return connect(e.message); }
    return modal(`<h3>ניהול</h3><p>${esc(e.message)}</p>`);
  }
  if ($('#modal').hidden) return;
  const brand = S.brand.own ? here.brand : now.brand;                          // a device with nothing of its own only follows
  const news = Object.keys(NAMES).filter(k => JSON.stringify(brand[k]) !== JSON.stringify(now.brand[k])).map(k => NAMES[k]);
  let words = now.words;
  const same = (a, b) => a[0] === b[0] && a[1] === b[1], pair = w => `${esc(w[0])} ← <b>${esc(w[1])}</b>`;
  const m = modal(`<h3>ניהול</h3><p class="help">מה שנשמר כאן חל בכל המכשירים, וגלוי לכל מי שנכנס לאתר.</p>
    <p class="back"><span class="grow"><b>לוגו ופרטים</b><small>${news.length ? 'ישתנה אצל כולם: ' + news.join(', ') : 'במכשיר הזה כמו אצל כולם'}</small></span><button class="btn small" id="g-look">לשנות</button></p>
    <p class="back"><span class="grow"><b>תיקוני מילים</b><small>לחיצה מוסיפה תיקון מהמילון שלך, או מורידה אותו</small></span></p><div class="n-row" id="g-words"></div>
    <button class="btn main" id="g-save">שמירה לכולם</button>
    <details class="acc"><summary>חזרה לגרסה קודמת</summary>${log.map((c, i) => `<p class="back"><span class="grow">${when(c.commit.author.date)}<small>${esc(/^הגדרות: (.*)/.exec(c.commit.message)?.[1] ?? 'עדכון של האתר')}</small></span>${i ? `<button class="btn small" data-c="${i}">לחזור לזאת</button>` : '<small>עכשיו</small>'}</p>`).join('')}</details>
    <p class="back"><span class="grow"></span><button class="btn small ghost" id="g-off">לנתק את המפתח מהדפדפן הזה</button></p>`);
  const go = $('#g-save', m), rest = mine.items.map(x => [x.wrong, x.right]).filter(w => !now.words.some(x => same(x, w)));
  const draw = () => {
    const all = [...now.words, ...rest];
    $('#g-words', m).innerHTML = all.map((w, i) => { const on = words.some(x => same(x, w)); return `<button class="n-to${on ? ' on' : ''}" aria-pressed="${on}" data-w="${i}">${pair(w)}</button>`; }).join('') || '<small>אין עדיין תיקונים</small>';
    $$('[data-w]', m).forEach(b => { b.onclick = () => { const w = all[b.dataset.w]; words = words.some(x => same(x, w)) ? words.filter(x => !same(x, w)) : [...words, w]; draw(); }; });
    go.disabled = !news.length && JSON.stringify(words) === JSON.stringify(now.words);
  };
  draw();
  const act = async (b, fn) => {
    b.disabled = true; toast('שומר…', false, true);
    try { await fn(); toast('נשמר. המכשירים האחרים יתעדכנו בעוד כמה דקות'); manage(); } catch (e) { b.disabled = false; toast(e.message, true); }
  };
  $('#g-look', m).onclick = () => brandBox();
  $('#g-off', m).onclick = () => { localStorage.removeItem(KEY); closeModal(); toast('המפתח נמחק מהדפדפן הזה'); };
  go.onclick = () => act(go, async () => {
    const files = S.brand.own ? Object.fromEntries(await Promise.all(Object.entries(here.files).map(async ([f, path]) => [f, await ask('file', { path })]))) : {};
    await save({ brand, words, sha: now.sha }, files, 'הגדרות: ' + [...news, ...(words === now.words ? [] : ['תיקוני מילים'])].join(', '));
  });
  $$('[data-c]', m).forEach(b => {
    b.onclick = () => {
      if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = 'בטוח? לחזור'; b.classList.add('navy'); return; }
      const c = log[b.dataset.c];
      act(b, async () => {
        const old = await settings(c.sha), files = {};
        for (const f of logos(old.brand)) files[f] = await hub(`contents/settings/${f}?ref=main`, { raw: true });
        await save({ ...old, sha: now.sha }, files, `הגדרות: חזרה לגרסה של ${when(c.commit.author.date)}`);
      });
    };
  });
}
