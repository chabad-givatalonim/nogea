// What stays on the device: the last ten videos, room that is given back, the same clip chosen again, and a page that closes again and again.
//   node tests/shelf.mjs <folder for results> <a short clip with speech> [old] [loop]
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { open, report } from './browser.mjs';

const [dir, clip, ...only] = process.argv.slice(2);
mkdirSync(dir, { recursive: true });
const choose = async page => { const [c] = await Promise.all([page.waitForEvent('filechooser'), page.locator('#drop').click()]); await c.setFiles(clip); };
const text = page => page.locator('#main').innerText().then(t => t.replace(/\s*\n\s*/g, ' | ').slice(0, 200));
const home = page => page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'home' && !document.querySelector('#load'), null, { timeout: 60000 });
const on = (page, screen, ms = 60000) => page.waitForFunction(s => typeof S !== 'undefined' && S.screen === s, screen, { timeout: ms, polling: 100 });
const ask = (page, what, args) => page.evaluate(async ([what, args]) => (await import('/site/page.js')).ask(what, args), [what, args]);
const kept = page => page.evaluate(async () => { let n = 0; for await (const f of (await (await navigator.storage.getDirectory()).getDirectoryHandle('nogea')).values()) n += (await f.getFile()).size; return Math.round(n / 1e6); });
const go = page => page.evaluate(() => document.querySelector('#top [data-do=home]').click()).then(() => home(page));
const make = async page => { await page.locator('#top [data-do=approve]').click(); await page.locator('#modal #yes').click(); await on(page, 'done'); };

const CASES = {
  async old(b, shot) {
    const { page } = b;
    await page.goto(b.url);
    await home(page);
    await choose(page);
    await on(page, 'edit');
    const word = page.locator('#rows .row textarea').first();
    await word.fill('ציפורים ' + await word.inputValue());
    await make(page);
    const full = (await ask(page, 'shelf'))[0], disk = await kept(page);
    report('a finished video is here in full', full.kind === 'done' && full.size > 1e7, `${Math.round(full.size / 1e6)} MB, the browser keeps ${disk} MB`);
    await go(page);
    await choose(page);
    await on(page, 'done');
    report('the same clip again: its video opens, and nothing is copied', (await ask(page, 'shelf')).length === 1 && await kept(page) === disk, await page.locator('#toast').innerText());

    // Twelve finished ones, one that was changed since and one that waits for a look. All of them copies of this one
    const left = await ask(page, 'py', { code: `
import json, shutil, server, project
from common import PROJECTS
E = server.ENGINE; p = project.all_projects()[0]; p.looked = 0
for i in range(13):
    d = PROJECTS / ("20250101-0000%02d-test" % i)
    shutil.copytree(p.dir, d)
    s = json.loads((d / "project.json").read_text())
    s.update(id=d.name, created=i, rendered=i, out="", sources=[], hidden=i == 12)
    if i == 0: s["rendered_sig"] = "changed"
    if i == 1: s["status"] = "review"
    (d / "project.json").write_text(json.dumps(s))
E.tidy()
out = [int(q.id[-7:-5]) if q.id.endswith("test") else 99 for q in project.all_projects() if not q.state.get("asleep")]
for i in range(13): project.forget("20250101-0000%02d-test" % i)
json.dumps(sorted(out))` });
    report('of older finished ones the last ten stay, and an unfinished or changed one is not touched', left === '[0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 99]', left);

    await ask(page, 'py', { code: 'import server; server.ENGINE.tidy(0)' });
    await ask(page, 'api', { path: '/api/dict' });
    await page.evaluate(() => call(`/api/p/${S.pid}/seen`, {}));               // it is also written down
    await page.reload();
    await on(page, 'done');
    await page.waitForFunction(() => document.querySelector('.done img')?.naturalWidth === 1080, null, { timeout: 10000 });
    const thin = (await ask(page, 'shelf'))[0];
    await shot('old');
    report('an old one keeps its texts and cover', thin.kind === 'old' && thin.size < 1.5e6 && !await page.locator('.done video').count() && await page.locator('[data-copy]').count() === 4, `${Math.round(thin.size / 1e3)} KB, the browser keeps ${await kept(page)} MB`);
    await go(page);
    await shot('list');
    await choose(page);
    await on(page, 'done');
    await page.locator('.done [data-do=edit]').click();
    await on(page, 'edit');
    report('its clip is chosen again: it opens for editing, with the corrections', (await word.inputValue()).startsWith('ציפורים '), await word.inputValue());
    await page.waitForFunction(() => S.pv, null, { timeout: 30000 });
    await make(page);
    await page.waitForFunction(() => document.querySelector('.done video')?.duration > 3, null, { timeout: 10000 });
    report('and comes out again', true, await text(page));

    await go(page);
    await page.locator('#top [data-do=settings]').click();
    await shot('settings');
    await page.locator('#modal .back .btn', { hasText: 'להראות' }).click();
    const row = page.locator('#modal [data-p]');
    await row.first().waitFor();
    await shot('room');
    for (const kind of ['old', undefined]) {
      await row.locator('button').click();
      if (kind) await shot('sure');
      await row.locator('button').click();
      await page.waitForFunction(async k => (await (await import('/site/page.js')).ask('shelf'))[0]?.kind === k, kind, { timeout: 10000 });
      await page.waitForFunction(k => k ? /נשארו/.test(document.querySelector('#modal [data-p]')?.innerText) : !document.querySelector('#modal [data-p]'), kind ?? '', { timeout: 10000 });
    }
    await page.waitForTimeout(500);
    report('room is given back, first the clip and then everything', await kept(page) === 0, `the browser keeps ${await kept(page)} MB`);
  },
  async loop(b, shot) {
    const { page } = b, tries = () => ask(page, 'py', { code: 'import project; str([p.state.get("tries") for p in project.all_projects()])' }), seen = [];
    page.on('dialog', d => d.accept());
    await page.goto(b.url);
    await home(page);
    await choose(page);
    for (let i = 0; i < 3; i++) {
      await page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'wait' && /תמלל/.test(document.querySelector('#main').innerText), null, { timeout: 60000 });
      seen.push(await tries());
      await page.reload();
    }
    await on(page, 'failed');
    await shot('loop');
    report('closed three times at the same step: it stops and says so', seen.join() === '[1],[2],[3]', await text(page));
    await page.locator('[data-do=retry]').click();
    await on(page, 'edit');
    report('and a second try goes on to the end', await tries() === '[0]');
  },
};
await Promise.all(Object.entries(CASES).filter(([k]) => !only.length || only.includes(k)).map(async ([name, run]) => {
  const b = await open({ page: { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true } });
  try { await run(b, k => b.page.screenshot({ path: join(dir, k + '.png') })); } catch (e) {
    report(name, false, String(e.message ?? e).split('\n')[0]);
    await b.page.screenshot({ path: join(dir, name + '-stopped.png') }).catch(() => { });
  } finally { await b.close(); }
}));
