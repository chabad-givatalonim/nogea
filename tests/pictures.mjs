// Pictures that the site puts in by itself: from its own shelf at once, and new ones from the free services. The services here are made up, so that the test is the same
// every time and nobody's quota is used. What is sent to them is checked: the description of a picture, and nothing else.
//   node tests/pictures.mjs <folder for results> <clip> <picture>          SHELF=real: the pictures that are really on the shelf, as a person sees them
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT, open, report } from './browser.mjs';

const [dir, clip, picture] = process.argv.slice(2);
mkdirSync(dir, { recursive: true });
const make = (name, w, h, more = '') => { spawnSync('ffmpeg', ['-y', '-v', 'error', '-i', picture, '-vf', `scale=${w}:${h}:force_original_aspect_ratio=increase,crop=${w}:${h}${more}`, join(dir, name)]); return readFileSync(join(dir, name)); };
const PICS = { shelf: make('shelf.jpg', 1080, 1920), other: make('other.jpg', 1080, 1920, ',hue=h=60'), small: make('small.jpg', 180, 320), quick: make('quick.png', 1152, 2048, ',hue=h=120'), crowd: make('crowd.webp', 768, 1344, ',hue=h=200') };
const b = await open({ page: { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } }), { page, context } = b;
const t0 = Date.now(), at = () => ((Date.now() - t0) / 1000).toFixed(1), out = [], bad = [];
page.on('pageerror', e => bad.push(String(e)));

// ---------- the made-up services ----------
const real = process.env.SHELF === 'real', how = { quick: 'ready', crowd: 'ready', looks: 0, off: real };
const give = (r, body, contentType = 'application/json') => r.fulfill({ status: 200, contentType, headers: { 'access-control-allow-origin': '*' }, body: typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body) });
await context.route(u => !u.href.startsWith(b.url) && /^https?:/.test(u.protocol), async r => {
  const q = r.request(), u = new URL(q.url()), sent = q.postData() ?? '', path = u.pathname;
  out.push({ host: u.host, path: path + u.search, method: q.method(), sent, headers: await q.allHeaders() });
  if (how.off) return r.abort('internetdisconnected');
  if (u.host === 'api.mymemory.translated.net') return give(r, { responseData: { translatedText: 'A boy running through a wheat field' } });
  if (u.host.endsWith('.hf.space')) {
    if (path === '/config') return give(r, { api_prefix: '/gradio_api', dependencies: [{ id: 0, api_name: 'other' }, { id: 2, api_name: 'generate' }] });
    if (path === '/gradio_api/info') return give(r, { named_endpoints: { '/generate': { parameters: [{ parameter_name: 'prompt', parameter_has_default: true, parameter_default: '', type: { type: 'string' } },
      { parameter_name: 'resolution', parameter_has_default: true, parameter_default: '1024x1024 ( 1:1 )', type: { enum: ['1024x1024 ( 1:1 )', '1152x2048 ( 9:16 )'] } }, { parameter_name: 'seed', parameter_has_default: true, parameter_default: 42, type: {} },
      { parameter_name: 'steps', parameter_has_default: true, parameter_default: 8, type: {} }, { parameter_name: 'random_seed', parameter_has_default: true, parameter_default: true, type: {} }] } } });
    if (path === '/gradio_api/queue/join') return give(r, { event_id: '1' });
    const tell = m => `data: ${JSON.stringify(m)}\n\n`, start = tell({ msg: 'estimation', rank: 0 }) + tell({ msg: 'process_starts' });
    if (path === '/gradio_api/queue/data') return give(r, start + (how.quick === 'ready' ? tell({ msg: 'process_completed', success: true, output: { data: [{ path: 'x', url: `https://${u.host}/gradio_api/file=/tmp/x.png` }, 7] } })
      : tell({ msg: 'process_completed', success: false, title: 'ZeroGPU quota exceeded', output: { error: 'You have exceeded your ZeroGPU quota (60s requested vs. 0s left). Try again in 3:20:10' } })) + tell({ msg: 'close_stream' }), 'text/event-stream');
    return give(r, PICS.quick, 'image/png');
  }
  if (path === '/api/v2/status/models') return give(r, [{ name: 'Z-Image-Turbo', count: 4, eta: 60 }, { name: 'Krea2-Turbo_fp8', count: 1, eta: 90 }]);
  if (path === '/api/v2/generate/async') return give(r, { id: 'order-' + out.length });
  if (path.startsWith('/api/v2/generate/check/')) return give(r, { done: how.crowd === 'ready' && ++how.looks > 1, faulted: false, is_possible: true, wait_time: 3, queue_position: how.crowd === 'ready' ? 40 : 5000 });
  return give(r, q.method() === 'DELETE' ? {} : { generations: [{ img: PICS.crowd.toString('base64'), censored: false }] });
});
// The shelf: two pictures for each idea of the engine
const ideas = JSON.parse(spawnSync('python3', ['-B', '-c', 'import sys, json; sys.path.insert(0, sys.argv[1]); import knowledge, scenes; print(json.dumps([k for k in [*knowledge.BY_ID, *scenes.BY_ID] if k != "rebbe"]))', join(ROOT, 'source/engine')], { encoding: 'utf8', env: { ...process.env, NOGEA_DATA: join(dir, 'x'), NOGEA_SHARED: join(dir, 'x'), NOGEA_RAW: join(dir, 'x'), NOGEA_OUT: join(dir, 'x'), NOGEA_MUSIC: join(dir, 'x'), NOGEA_LIGHT: '1' } }).stdout);
if (!real) await context.route('**/shelf/**', r => { const f = new URL(r.request().url()).pathname; return f.endsWith('.json') ? give(r, Object.fromEntries(ideas.map(k => [k, [`${k}-1.jpg`, `${k}-2.jpg`]]))) : give(r, f.includes('/small/') ? PICS.small : f.endsWith('-1.jpg') ? PICS.shelf : PICS.other, 'image/jpeg'); });
await context.route('**/source/engine/pictures.py', async r => { const q = await r.fetch(), t = await q.text(), quick = t.replace('next=time.time() + 45, eta', 'next=time.time() + 1, eta').replace('min(90, max(15, left / 3))', '1'); if (quick.length === t.length) throw new Error('pictures.py changed'); await r.fulfill({ response: q, body: quick }); });

let n = 0;
const shot = name => page.screenshot({ path: join(dir, `${String(++n).padStart(2, '0')}-${name}.png`), scale: 'css' });
const tap = s => page.locator(s).first().click();
const files = async (click, f) => { const [c] = await Promise.all([page.waitForEvent('filechooser'), click()]); await c.setFiles(f); };
const wait = (fn, arg = null, timeout = 30000) => page.waitForFunction(fn, arg, { timeout });
const state = id => page.evaluate(id => { const m = S.data.doc.broll.find(m => m.id === id), f = S.data.files[m.file]; return { file: m.file, ai: f?.ai, ok: f?.ok, name: f?.name, lib: f?.lib, w: f?.w, h: f?.h, job: S.data.pics.jobs[id]?.st }; }, id);
const services = () => out.map(q => q.host);
try {
  await page.goto(b.url);
  await wait(() => document.querySelector('#drop')?.onclick);
  await files(() => tap('#drop'), clip);
  await page.waitForSelector('#rows .row', { timeout: 120000 });
  const ready = Date.now();
  console.log('  ready for review', at());
  await tap('[data-tab=pic]');
  await shot('first');
  if (real) {          // the shelf as it is, and services that nobody answers at: what is ready comes in, and the video is made with it
    await page.evaluate(() => { const L = live(), say = ['זה היה בבית המקדש', 'ומשה עומד מול הסנה הבוער', 'והתפילין על היד שלך']; say.forEach((text, i) => push({ op: 'text', id: L[2 + 3 * i].id, text })); });
    await wait(() => !Q.list.length && !Q.busy && ['temple', 'bush', 'tefillin'].every(k => S.data.doc.broll.some(m => m.kid === k)));
    const has = JSON.parse(readFileSync(join(ROOT, 'shelf/shelf.json'), 'utf8')), all = await page.evaluate(() => S.data.doc.broll.map(m => ({ id: m.id, kid: m.kid }))), due = all.filter(m => has[m.kid]);
    await wait(ids => ids.every(id => S.data.doc.broll.find(m => m.id === id).file), due.map(m => m.id));
    const got = await Promise.all(due.map(async m => ({ ...m, ...await state(m.id) })));
    report('what is on the shelf is in the video at once', due.length && got.every(m => m.ai === 1 && m.w === 864 && m.h === 1536 && has[m.kid].some(f => m.lib === 'site.' + f)), `${all.map(m => m.kid + (has[m.kid] ? '' : ' (not on the shelf yet)')).join(', ')}, ${((Date.now() - ready) / 1000).toFixed(1)} s after the review opened`);
    for (const m of due) { await page.evaluate(id => seeMoment(id), m.id); await page.waitForTimeout(1200); await shot('real-' + m.kid); await page.locator(`.mom[data-id="${m.id}"] [data-m=good]`).click({ timeout: 1500 }).catch(() => { }); }
    await tap('#top [data-do=approve]');
    await page.waitForSelector('#modal #yes');
    await shot('approve');
    await tap('#yes');
    await wait(() => S.screen === 'done' || S.state.projects[0].status === 'error', null, 240000);
    await shot('done');
    const [film] = await Promise.all([page.waitForEvent('download'), tap('#d-save')]);
    await film.saveAs(join(dir, 'real.mp4'));
    const end = await page.evaluate(() => ({ status: S.state.projects[0].status, shown: S.data.scene.broll.length }));
    report('and in the finished one', end.status === 'done' && end.shown === due.length, JSON.stringify(end));
    throw null;
  }
  await wait(() => S.data.doc.broll.length && S.data.doc.broll.every(m => m.file || m.real));
  const M = await page.evaluate(() => S.data.timeline.broll.map(b => b.id)), first = await state(M[0]);
  await shot('shelf');
  report('every moment has a picture of the shelf at once', first.ai === 1 && first.w === 1080 && /^site\./.test(first.lib), `${M.length} moments, ${((Date.now() - ready) / 1000).toFixed(1)} s after the review opened; ${JSON.stringify(first)}`);
  report('and nothing went out for them', !out.length, services().join(' '));
  await page.evaluate(id => seeMoment(id), M[0]);
  await page.waitForTimeout(1500);
  await shot('seen');

  // another picture: the next one of the shelf, and then a new one
  const button = (id, what) => page.locator(`.mom[data-id="${id}"] [data-m=${what}]`), changed = (id, was) => wait(([id, was]) => { const m = S.data.doc.broll.find(m => m.id === id); return m.file && m.file !== was; }, [id, was]);
  await button(M[0], 'again').click();
  await changed(M[0], first.file);
  const second = await state(M[0]);
  report('another picture: also from the shelf', second.lib !== first.lib && /^site\./.test(second.lib) && !out.length, `${first.lib} ${second.lib}`);
  await button(M[0], 'again').click();
  await page.waitForTimeout(300);
  await shot('painting');
  await changed(M[0], second.file);
  const third = await state(M[0]);
  await shot('new');
  report('and then a new one, that waits for approval', third.ai === 1 && !third.ok && third.w === 1152 && /\.jpeg$/.test(third.name) && services().every(h => h.endsWith('.hf.space')), `${JSON.stringify(third)}; ${out.map(q => q.path.slice(0, 40)).join(' ')}`);
  await page.evaluate(id => seeMoment(id), M[0]);
  await page.waitForTimeout(1500);
  await shot('new-seen');
  const joined = JSON.parse(out.find(q => q.path.startsWith('/gradio_api/queue/join')).sent);
  report('the size that was asked for', joined.data[1] === '1152x2048 ( 9:16 )' && joined.fn_index === 2, JSON.stringify(joined.data).slice(0, 200));
  const asked = out.findIndex(q => q.path.startsWith('/gradio_api/queue/data'));
  report('asked once, and heard under the same name', out.filter(q => q.path.startsWith('/gradio_api/queue/join')).length === 1 && out[asked].path.includes(joined.session_hash));

  // a description in the person's own words, when the quick painter has nothing more to give today
  how.quick = 'quota';
  out.length = 0;
  await tap('#addm');
  await page.locator('#modal [data-line]:not([disabled])').nth(-3).click();
  await wait(n => S.data.timeline.broll.length > n && !Q.list.length, M.length);
  M.push(...await page.evaluate(M => S.data.timeline.broll.map(b => b.id).filter(id => !M.includes(id)), M));
  await wait(id => S.data.pics.jobs[id]?.st === 'need', M.at(-1));
  await shot('added');
  report('a moment that was added waits for a word of the person', !out.length);
  const own = 'ילד רץ בשדה חיטה', ta = page.locator(`.mom[data-id="${M.at(-1)}"] textarea`), before = await state(M.at(-1));
  await ta.fill(own);
  await ta.evaluate(t => t.blur());
  await wait(id => S.data.pics.jobs[id]?.go, M.at(-1));
  await shot('ordered');
  await wait(([id, was]) => { const m = S.data.doc.broll.find(m => m.id === id); return m.file && m.file !== was; }, [M.at(-1), before.file], 60000);
  const mine = await state(M.at(-1));
  await shot('volunteers');
  report('a picture by the words of the person, from the volunteers', mine.ai === 1 && !mine.ok && mine.w === 768 && services().includes('api.mymemory.translated.net') && services().includes('aihorde.net'), JSON.stringify(mine));
  const order = JSON.parse(out.find(q => q.path.startsWith('/api/v2/generate/async')).sent);
  report('the order', /^A boy.* running through a wheat field/.test(order.prompt) && order.r2 === false && order.nsfw === false && out.filter(q => q.path.startsWith('/api/v2/generate/async')).length === 1, order.prompt.slice(0, 160));
  const said = await page.evaluate(() => S.data.doc.lines.flatMap(l => l.words.map(w => w.t))), text = out.map(q => decodeURIComponent((q.path + ' ' + q.sent + ' ' + JSON.stringify(q.headers)).replace(/%(?![0-9A-F]{2})/gi, ' ')).replaceAll('+', ' ').replaceAll(own, '')).join(' ');
  report('only the description goes out: no word of the talk, no name and no address of a page', !/[א-ת]/.test(text) && !out.some(q => q.headers.referer || q.headers.cookie), (text.match(/[א-ת]+/g) ?? []).slice(0, 5).join(' ') || `${said.length} words of the talk, ${out.length} requests to ${[...new Set(services())].join(', ')}`);

  // no network at all: the pictures wait, and the video does not
  how.off = true;
  const left = await state(M.at(-1));
  await page.locator(`.mom[data-id="${M.at(-1)}"] textarea`).fill('ילדה מדליקה נר');
  await page.locator(`.mom[data-id="${M.at(-1)}"] textarea`).evaluate(t => t.blur());
  await page.waitForTimeout(4000);
  await shot('offline');
  report('no network: the picture that was there stays, and nobody is told of an error', (await state(M.at(-1))).file === left.file && !await page.locator('.toast.bad, #toast.bad').count());

  // an hour when the line of the volunteers is longer than an order lives there: a plain sentence, and the order is taken back
  Object.assign(how, { off: false, crowd: 'busy' });
  out.length = 0;
  const card = page.locator(`.mom[data-id="${M.at(-1)}"]`);
  await button(M.at(-1), 'clear').click();
  await wait(id => !S.data.doc.broll.find(m => m.id === id).file, M.at(-1));
  await card.locator('textarea').fill('סבתא מוזגת תה');
  await card.locator('textarea').evaluate(t => t.blur());
  const busy = await card.locator('.say2', { hasText: 'השירותים החינמיים שמציירים עמוסים עכשיו' }).waitFor({ timeout: 25000 }).then(() => true, () => false);
  await page.waitForTimeout(500);
  await shot('busy');
  report('a busy hour is said in plain words', busy && await button(M.at(-1), 'again').innerText() === 'נסה שוב' && out.filter(q => q.method === 'DELETE').length === 1, await card.locator('.say2').innerText().catch(() => 'no words'));
  for (let i = 0; i < 4 && (await state(M.at(-1))).file !== left.file; i++) { await tap('[data-do=undo]'); await wait(() => !Q.list.length && !Q.busy); await page.waitForTimeout(400); }
  report('and what was there comes back with undo', (await state(M.at(-1))).file === left.file);

  // approval: what nobody approved is shown first
  await button(M[0], 'good').click();
  await wait(id => S.data.files[S.data.doc.broll.find(m => m.id === id).file].ok === 'user', M[0]);
  await tap('#top [data-do=approve]');
  await page.waitForSelector('#modal #yes');
  const looks = await page.locator('#modal .look button').count();
  await shot('approve');
  report('a picture that was not approved is shown before the video is made', looks >= 1, `${looks} to look at`);
  await tap('#yes');
  await wait(() => S.screen === 'done' || S.state.projects[0].status === 'error', null, 240000);
  await shot('done');
  const end = await page.evaluate(async () => { const p = S.state.projects[0], d = S.data.doc; return { status: p.status, error: p.error, shown: S.data.scene.broll.length, files: d.broll.filter(m => m.file).length }; });
  report('the finished video has them all', end.status === 'done' && end.shown === end.files && end.files === M.length, JSON.stringify(end));

  // the settings: off means that nothing is made
  await page.evaluate(() => { go(''); });
  await wait(() => S.screen === 'home');
  await page.evaluate(() => settingsBox());
  await page.waitForTimeout(400);
  await shot('settings');
  report('it can be turned off, and says what goes out', await page.locator('#s-pics').isVisible() && await page.locator('#s-pics').isChecked() && /רק התיאור של התמונה/.test(await page.locator('#modal').innerText()) && !await page.locator('#acc').isVisible());
} catch (e) { if (e) { await shot('stopped').catch(() => { }); report('the path', false, String(e.message ?? e).slice(0, 700)); } } finally {
  report('no errors', !bad.length, bad.slice(0, 5).join(' | '));
  await b.close();
}
