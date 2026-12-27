// "ניהול": what is saved for every device. GitHub itself is not asked here: a small stand-in answers in its place, with the same addresses and the same refusals.
//   node tests/manage.mjs <folder for results> <a picture for a logo> [a short clip with speech: a whole video with the new look, new.mp4 and new.jpg]
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { open, report, ROOT } from './browser.mjs';

const [dir, logo, clip] = process.argv.slice(2);
mkdirSync(dir, { recursive: true });

// ---------- the repository ----------
const files = new Map([['settings.json', readFileSync(join(ROOT, 'settings.json'))]]), commits = [], asked = [], sha = b => createHash('sha1').update(b).digest('hex');
const commit = message => commits.unshift({ message, date: new Date(Date.UTC(2026, 11, 27, 8, commits.length * 7)).toISOString(), sha: sha(message + commits.length), files: new Map(files) });
commit('The first settings');
const GOOD = 'github_pat_good', WEAK = 'github_pat_weak';
async function hub(route) {
  const q = route.request(), u = new URL(q.url()), path = decodeURIComponent(u.pathname.replace('/repos/chabad-givatalonim/nogea/', '')), key = (await q.allHeaders()).authorization?.replace('Bearer ', '');
  const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'Authorization, Content-Type', 'access-control-allow-methods': 'GET, POST, PATCH, PUT, DELETE' };
  const say = (status, json) => route.fulfill({ status, headers: { ...cors, 'content-type': 'application/json' }, body: JSON.stringify(json) });
  if (q.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
  asked.push(`${q.method()} ${path}`);
  if (key && ![GOOD, WEAK].includes(key)) return say(401, { message: 'Bad credentials' });
  if (q.method() !== 'GET' && key !== GOOD) return say(403, { message: 'Resource not accessible by personal access token' });
  if (path === 'git/blobs') return say(201, { sha: sha('x') });
  if (path === 'commits') return say(200, commits.filter((c, i) => !commits[i + 1] || c.files.get('settings.json') !== commits[i + 1].files.get('settings.json')).map(c => ({ sha: c.sha, commit: { message: c.message, author: { name: 'test', date: c.date } } })));
  const f = path.replace('contents/', ''), ref = u.searchParams.get('ref'), at = ref && ref !== 'main' ? commits.find(c => c.sha === ref).files : files;
  if (q.method() === 'PUT') {
    const j = q.postDataJSON(), was = files.get(f);
    if (was && !j.sha) return say(422, { message: 'Invalid request. "sha" wasn\'t supplied.' });
    if (was && j.sha !== sha(was)) return say(409, { message: `${f} does not match ${j.sha}` });
    files.set(f, Buffer.from(j.content, 'base64'));
    commit(j.message);
    return say(was ? 200 : 201, { content: { sha: sha(files.get(f)) } });
  }
  const one = at.get(f), inside = [...at.keys()].filter(k => k.startsWith(f + '/'));
  if (one && /raw/.test((await q.allHeaders()).accept)) return route.fulfill({ status: 200, headers: cors, body: one });
  if (one) return say(200, { sha: sha(one), encoding: 'base64', content: one.toString('base64').replace(/.{60}/g, '$&\n') });
  return inside.length ? say(200, inside.map(k => ({ name: k.slice(f.length + 1), sha: sha(at.get(k)) }))) : say(404, { message: 'Not Found' });
}

// ---------- two devices ----------
const home = page => page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'home' && !document.querySelector('#load'), null, { timeout: 60000 });
async function device(late) {                                                    // late: the site itself still shows what it had before
  const b = await open({ page: { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true } }), old = files.get('settings.json');
  b.late = late;
  await b.context.route('https://api.github.com/**', hub);
  await b.context.route(u => u.href.startsWith(b.url + 'settings'), r => {
    const f = new URL(r.request().url()).pathname.slice(1), body = b.late ? (f === 'settings.json' ? old : null) : files.get(f);
    return body ? r.fulfill({ status: 200, body }) : r.fulfill({ status: 404 });
  });
  await b.page.goto(b.url);
  await home(b.page);
  return b;
}
const look = page => page.evaluate(async () => {
  const i = await createImageBitmap(await (await fetch(`/logo/nogea?v=${S.brand.v}`)).blob()), x = new OffscreenCanvas(1, 1).getContext('2d');
  x.drawImage(i, 0, 0, 1, 1);
  return { hi: S.brand.hi, tags: S.brand.tags.join(' '), own: S.brand.own, logo: [...x.getImageData(0, 0, 1, 1).data].slice(0, 3).join(), words: (await call('/api/dict')).items.map(w => w.wrong + '>' + w.right).join() };
});
const box = page => page.locator('#modal .box');
const said = (page, t) => page.waitForFunction(t => document.querySelector('#toast').innerText.includes(t), t, { timeout: 15000 }).catch(async () => { throw new Error(`waited for "${t}", and it said "${await page.locator('#toast').innerText()}"`); });
async function manage(page) {
  await page.evaluate(() => { closeModal(); document.querySelector('#top [data-do=settings]').click(); });
  await page.locator('#modal .back', { hasText: 'ניהול' }).locator('button').click();
}
const settings = () => JSON.parse(files.get('settings.json'));

async function movie(b) {
  const { page } = b, on = s => page.waitForFunction(s => S.screen === s, s, { timeout: 120000 });
  const [f] = await Promise.all([page.waitForEvent('filechooser'), page.locator('#drop').click()]);
  await f.setFiles(clip);
  await on('edit');
  await page.locator('#top [data-do=approve]').click();
  await page.locator('#modal #yes').click();
  await on('done');
  for (const [id, name] of [['#d-save', 'new.mp4'], ['#d-cover', 'new.jpg']]) {
    await page.waitForFunction(id => document.querySelector(id).href, id);
    writeFileSync(join(dir, name), Buffer.from(await page.locator(id).evaluate(async a => { const u = new Uint8Array(await (await fetch(a.href)).arrayBuffer()); let s = ''; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); }), 'base64'));
  }
  report('a video with the new look', true, join(dir, 'new.mp4'));
  await b.close();
}

try {
  const [a, c] = await Promise.all([device(true), device(false)]), { page } = a, first = await look(page);
  await manage(page);
  await page.locator('#g-key').waitFor();
  await page.screenshot({ path: join(dir, 'key.png') });
  await box(page).evaluate(b => { b.scrollTop = 1e5; });
  await page.screenshot({ path: join(dir, 'key2.png') });
  const why = [];
  for (const k of ['nonsense', WEAK, GOOD]) {
    await page.locator('#g-key').fill(k);
    await page.locator('#g-ok').click();
    if (k !== GOOD) { await page.waitForFunction(() => !/בודק|^$/.test(document.querySelector('#g-why').textContent)); why.push(await page.locator('#g-why').innerText()); }
  }
  await page.locator('#g-save').waitFor();
  report('a wrong key, and a key that may not write, get a plain sentence', why.length === 2 && why[0] !== why[1], why.join(' | '));
  report('nothing to save yet', await page.locator('#g-save').isDisabled());

  await page.evaluate(() => call('/api/dict', { wrong: 'קידוש לבנא', right: 'קידוש לבנה' }));
  await page.locator('#g-look').click();
  await page.locator('[data-hue=hi][data-c="#7fd4ff"]').click();
  await page.waitForFunction(() => S.brand.hi === '#7fd4ff');
  await page.locator('#b-tags').fill('#נוגע_בפרשה #חבד');
  await page.locator('#b-tags').press('Enter');
  await page.waitForFunction(() => S.brand.tags.length === 2);
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.locator('[data-row=nogea] [data-swap]').click()]);
  await chooser.setFiles(logo);
  await page.waitForFunction(() => S.brand.changed.includes('nogea'));
  await box(page).evaluate(b => { b.scrollTop = 0; });
  await page.waitForTimeout(700);
  await page.screenshot({ path: join(dir, 'brand.png') });
  const mine = await look(page);
  report('changes on this device only, and it says so', mine.own && await page.locator('#b-own').isVisible() && settings().at === 0);
  await page.locator('#b-own .navy').click();
  await page.locator('#g-words [data-w]').first().click();
  await page.waitForTimeout(200);
  await page.screenshot({ path: join(dir, 'manage.png') });
  const news = await page.locator('#modal .back').first().innerText();
  asked.length = 0;
  await page.locator('#g-save').click();
  await said(page, 'נשמר');
  const S1 = settings();
  report('saved for everybody: the logo files first, then the settings that name them', S1.brand.hi === '#7fd4ff' && S1.brand.nogea?.name === 'logo.png' && files.has('settings/' + S1.brand.nogea.disc) && S1.words.join() === 'קידוש לבנא,קידוש לבנה'
    && asked.filter(x => x.startsWith('PUT')).at(-1) === 'PUT contents/settings.json', `${commits[0].message}; ${asked.filter(x => x.startsWith('PUT')).length} files`);
  report('and the window said what will change', /צבע ההדגשה/.test(news) && /האשטגים/.test(news) && /הלוגו הראשי/.test(news), news.replace(/\n/g, ' '));

  await page.reload();                                                           // the site itself needs a few minutes. This device already knows
  await home(page);
  const after = await look(page);
  report('this device keeps it while the site is still being updated', after.hi === mine.hi && after.logo === mine.logo && !after.own);
  a.late = false;
  await c.page.reload();
  await home(c.page);
  const other = await look(c.page);
  report('another device opens with the same logo, colour, hashtags and words', JSON.stringify(other) === JSON.stringify({ ...mine, own: false }), JSON.stringify(other));

  const film = clip && movie(await device(false)).catch(e => report('a video with the new look', false, String(e)));

  // The other device changes something for itself
  await c.page.evaluate(() => call('/api/brand', { hi: '#ffffff' }).then(dress));
  await manage(page);
  await page.locator('#g-words .on').click();
  await page.locator('#g-save').click();
  await said(page, 'נשמר');
  await c.page.reload();
  await home(c.page);
  const kept = await look(c.page);
  await c.page.evaluate(() => brandBox());
  await c.page.locator('#b-own button').first().click();
  await c.page.waitForFunction(() => S.brand.own === false);
  report('a device with its own details keeps them, until it asks for those of everybody', kept.hi === '#ffffff' && kept.own && (await look(c.page)).hi === '#7fd4ff' && settings().words.length === 0);

  // An earlier version
  await manage(page);
  await page.locator('#modal details summary').click();
  await page.waitForTimeout(200);
  await box(page).evaluate(b => { b.scrollTop = 1e5; });
  await page.screenshot({ path: join(dir, 'back.png') });
  for (let i = 0; i < 2; i++) await page.locator('[data-c="1"]').click();
  await said(page, 'נשמר');
  const second = await look(page);
  report('back to the version before', settings().words.length === 1 && settings().brand.hi === '#7fd4ff' && second.logo === mine.logo, commits[0].message);
  await page.waitForFunction(() => document.querySelectorAll('[data-c]').length === 3);
  await page.locator('#modal details summary').click();
  for (let i = 0; i < 2; i++) await page.locator('[data-c="3"]').click();
  await page.waitForFunction(() => S.brand.hi === '#ffcb47', null, { timeout: 15000 });
  report('back to the first version of all', JSON.stringify({ ...await look(page), words: '' }) === JSON.stringify({ ...first, words: '' }) && !Object.keys(settings().brand).length);

  // Two devices at the same moment
  await page.waitForFunction(() => document.querySelectorAll('[data-c]').length === 4);
  files.set('settings.json', Buffer.from(JSON.stringify({ ...settings(), at: settings().at + 1 })));
  await page.locator('#g-words [data-w]').first().click();
  await page.locator('#g-save').click();
  await said(page, 'השתנו בינתיים');
  report('two devices do not write over each other', true, await page.locator('#toast').innerText());
  await a.close(); await c.close(); await film;
} catch (e) { report('stopped', false, String(e.stack ?? e).split('\n').slice(0, 3).join(' ')); process.exit(1); }
