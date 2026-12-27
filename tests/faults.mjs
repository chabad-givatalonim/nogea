// What the page says when something is wrong, and that the work goes on afterwards.
//   node tests/faults.mjs <folder for results> <a short clip with speech> <folder with hevc.mov mute.mov quiet.mov spatial.mov text.mp4> [names of cases]
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { open, report } from './browser.mjs';

const [dir, clip, odd, ...only] = process.argv.slice(2);
mkdirSync(dir, { recursive: true });
const phone = { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true };
const choose = async (page, f) => { const [c] = await Promise.all([page.waitForEvent('filechooser'), page.locator('#drop').click()]); await c.setFiles(f); };
const text = (page, s = '#main') => page.locator(s).innerText().then(t => t.replace(/\s*\n\s*/g, ' | ').slice(0, 260));
const home = page => page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'home' && !document.querySelector('#load'), null, { timeout: 60000 });
const status = (page, want, ms = 60000) => page.waitForFunction(w => typeof S !== 'undefined' && w.includes(S.state?.projects[0]?.status), want, { timeout: ms, polling: 100 });

const CASES = {
  async files(b, shot) {                                                       // files that cannot be edited
    const { page } = b;
    await page.goto(b.url + '');
    await home(page);
    for (const f of ['text.mp4', 'hevc.mov']) {
      await page.evaluate(() => { document.querySelector('#toast').className = ''; });
      await choose(page, join(odd, f));
      await page.waitForFunction(() => /show|bad|on|err/.test(document.querySelector('#toast').className), null, { timeout: 20000 });
      report(`${f}: a plain sentence, and the first screen stays`, await page.evaluate(() => S.screen === 'home'), await text(page, '#toast'));
    }
    await shot('hevc');
    for (const f of ['mute.mov', 'quiet.mov']) {
      await choose(page, join(odd, f));
      await page.waitForFunction(() => S.screen === 'failed' || S.screen === 'edit', null, { timeout: 60000 });
      report(`${f}`, true, await text(page));
      await shot(f.slice(0, 5));
      await page.locator('#top [data-do=home]').first().click();
      await home(page);
    }
  },
  async old(b, shot) {
    await b.page.addInitScript(() => { delete window.VideoEncoder; });
    await b.page.goto(b.url + '');
    await b.page.waitForSelector('.center h2', { timeout: 10000 });
    await shot('old');
    report('an old browser', true, await text(b.page));
  },
  async tabs(b, shot) {
    const { page } = b;
    await page.goto(b.url + '');
    await home(page);
    const two = await b.context.newPage();
    await two.goto(b.url + '');
    await two.waitForSelector('#again', { timeout: 60000 });
    report('a second tab', true, await text(two));
    await page.close();
    await two.locator('#again').click();
    await home(two);
    report('and after the first one is closed it opens', true);
  },
  async net(b, shot) {                                                         // the network is lost while the editor loads
    const { page } = b, f = '**/pyodide.asm.wasm';
    await page.route(f, r => r.abort());
    await page.goto(b.url + '');
    await page.waitForSelector('#again', { timeout: 60000 });
    await shot('net');
    report('no network while it loads', true, await text(page));
    await page.unroute(f);
    await page.locator('#again').click();
    await home(page);
    report('and with a network it opens', true);
  },
  async model(b, shot) {                                                       // and while the transcriber loads
    const { page } = b, f = '**/ear.bin';
    await b.context.route(f, r => r.abort());
    await page.goto(b.url + '');
    await home(page);
    await choose(page, clip);
    await page.waitForFunction(() => S.screen === 'failed', null, { timeout: 60000 });
    await shot('model');
    report('no network when the transcriber is needed', true, await text(page));
    await b.context.unroute(f);
    await page.locator('[data-do=retry]').click();
    await page.waitForSelector('#rows .row', { timeout: 60000 });
    report('and a second try works', true);
  },
  async leave(b, shot) {                                                       // the page is closed in the middle of the work
    const { page } = b;
    page.on('dialog', d => d.accept());
    await page.goto(b.url + '');
    await home(page);
    await choose(page, clip);
    await page.waitForFunction(() => S.screen === 'wait' && /תמלל/.test(document.querySelector('#main').innerText), null, { timeout: 60000 });
    await page.reload();                                                       // the address remembers which video was open
    await page.waitForSelector('#rows .row', { timeout: 60000 });
    report('closed while it transcribes: goes on by itself', true);
    await page.waitForFunction(() => S.pv, null, { timeout: 30000 });
    await page.locator('#top [data-do=approve]').click();
    const yes = page.locator('#modal #yes');
    await yes.click();                                                         // a place that is left to check
    await page.waitForFunction(() => S.state.projects[0].status === 'rendering' && S.state.projects[0].progress > 0.3, null, { timeout: 60000 });
    await page.reload();
    await page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'wait', null, { timeout: 30000 });
    await shot('back');
    await status(page, ['done']);
    report('closed while it makes the video: goes on by itself', true);
  },
  async apps(b, shot) {                                                        // another app is opened, and the phone takes the video chip away
    const { page } = b, inside = code => page.evaluate(async code => (await import(new URL('site/page.js', location.href).href)).ask('py', { code: `import js; js.eval(${JSON.stringify(code)}); 0` }), code);
    const away = off => page.evaluate(off => { Object.defineProperty(document, 'hidden', { value: off, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); }, off);
    const share = n => page.waitForFunction(n => S.state.projects[0].status === 'rendering' && S.state.projects[0].progress > n, n, { timeout: 60000, polling: 50 });
    await b.context.route('**/site/worker.js', async r => { const q = await r.fetch(); await r.fulfill({ response: q, body: (await q.text()).replace('now - moved > 45e3', 'now - moved > 4e3') }); });
    await page.goto(b.url + '');
    await home(page);
    await choose(page, clip);
    await page.waitForFunction(() => S.screen === 'edit' && S.pv, null, { timeout: 90000 });
    await page.locator('#top [data-do=approve]').click();
    await page.locator('#modal #yes').click();
    await share(0.2);
    await away(true);
    await inside(`{ const P = VideoEncoder.prototype, real = P.encode; self.taken = 0; P.encode = function (...a) { if (!self.taken++) throw new DOMException('Codec reclaimed due to inactivity.', 'QuotaExceededError'); return real.apply(this, a); }; }`);
    await page.waitForTimeout(1500);
    report('the chip is taken: it waits, and nobody is told of an error', await page.evaluate(() => S.state.projects[0].status) === 'rendering');
    await away(false);
    await share(0.3);
    await inside(`{ const P = VideoDecoder.prototype, { decode, flush } = P, end = Date.now() + 3000, mute = new Set(); P.decode = function (...a) { if (Date.now() < end) mute.add(this); if (!mute.has(this)) return decode.apply(this, a); }; P.flush = function () { return mute.has(this) ? new Promise(() => { }) : flush.apply(this); }; }`);
    await status(page, ['done', 'error'], 90000);
    await shot('apps');
    report('and back again, also from a chip that went silent: the video is ready', await page.evaluate(() => S.state.projects[0].status) === 'done', await text(page));
  },
  async back(b, shot) {                                                        // the back button of a phone, and Safari's fields that do not grow by themselves
    const { page } = b;
    await page.addInitScript(() => { const real = CSS.supports.bind(CSS); CSS.supports = (...a) => !/field-sizing/.test(a[0]) && real(...a); });
    await b.context.route('**/source/web/app.css', async r => { const q = await r.fetch(); await r.fulfill({ response: q, body: (await q.text()).replaceAll('field-sizing: content;', '') }); });
    await page.goto(b.url + '');
    await home(page);
    await choose(page, clip);
    await page.waitForFunction(() => S.screen === 'edit' && S.pv, null, { timeout: 90000 });
    await page.waitForTimeout(1700);
    await page.locator('[data-tab=cov]').click();
    await page.waitForTimeout(400);
    await shot('grown');
    const small = await page.evaluate(() => [...document.querySelectorAll('.txts textarea')].filter(t => t.scrollHeight > t.clientHeight + 1).length);
    report('fields that grow with their text', !small && await page.evaluate(() => Math.max(...[...document.querySelectorAll('.txts textarea')].map(t => t.offsetHeight))) > 80);
    const now = () => page.evaluate(() => [S.screen, !document.querySelector('#modal').hidden, !!document.querySelector('.edit.large')].join()), back = async () => { await page.goBack(); await page.waitForTimeout(500); return now(); };
    await page.locator('#large').click();
    await page.locator('#top [data-do=approve]').click();
    await page.waitForTimeout(300);
    const list = [await now(), await back(), await back(), await back()];
    report('back: the window, the large picture, the list', list.join(' ') === 'edit,true,true edit,false,true edit,false,false home,false,false', list.join(' '));
    await page.locator('.vid [data-do=open]').first().click();
    await page.waitForFunction(() => S.screen === 'edit', null, { timeout: 15000 });
    await page.waitForTimeout(300);
    await page.reload();
    await page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'edit', null, { timeout: 60000 });
    report('and after the page was opened again', await back() === 'home,false,false');
    await page.goBack();
    await page.waitForTimeout(500);
    report('from the list it leaves the site', !page.url().startsWith(b.url), page.url());
  },
  async two(b) {                                                               // a new iPhone writes the sound twice, once in a way that others cannot read
    const { page } = b;
    await page.goto(b.url + '');
    await home(page);
    await choose(page, join(odd, 'spatial.mov'));
    await page.waitForFunction(() => ['edit', 'failed'].includes(S.screen), null, { timeout: 90000 });
    report('two sound tracks', await page.evaluate(() => S.screen === 'edit' && S.data.doc.lines.length > 1), await text(page, '#rows').catch(() => 'no lines'));
  },
  async room(b, shot) {
    const { page } = b;
    await b.context.route('**/site/worker.js', async r => { const q = await r.fetch(); await r.fulfill({ response: q, body: (await q.text()).replace('free = e.quota - e.usage', 'free = 1e8') }); });
    await page.goto(b.url + '');
    await home(page);
    await choose(page, clip);
    await page.waitForFunction(() => document.querySelector('#toast').innerText, null, { timeout: 20000 });
    await shot('full');
    report('no room on the device', await page.evaluate(() => S.screen === 'home'), await text(page, '#toast'));
  },
};
const todo = Object.entries(CASES).filter(([k]) => !only.length || only.includes(k));
await Promise.all([0, 1, 2].map(async () => {                                  // three at a time
  for (let c; (c = todo.shift());) {
    const [name, run] = c, b = await open({ page: phone });
    try { await run(b, k => b.page.screenshot({ path: join(dir, k + '.png') })); } catch (e) {
      report(name, false, String(e.message ?? e).split('\n')[0]);
      await b.page.screenshot({ path: join(dir, name + '-stopped.png') }).catch(() => { });
    } finally { await b.close(); }
  }
}));
