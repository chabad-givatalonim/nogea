// The whole path on the page itself, at the size of a phone: choose a clip, wait, review, add a picture and a melody, approve, and the finished file.
//   node tests/page.mjs <folder for results> <clip> [picture] [added clip] [melody]        WIDE=1: a computer's screen instead
//   LAZY=1: the sound is not loaded before it is played, as on an iPhone
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { open, opening, report } from './browser.mjs';

const [dir, clip, picture, extra, tune] = process.argv.slice(2), wide = !!process.env.WIDE;
mkdirSync(dir, { recursive: true });
const b = await open({ page: wide ? { viewport: { width: 1280, height: 800 } } : { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } }), { page } = b;
const t0 = Date.now(), at = () => ((Date.now() - t0) / 1000).toFixed(1), out = [], bad = [];
page.on('request', q => { if (!q.url().startsWith(b.url) && !/^(blob|data):/.test(q.url())) out.push(q.url()); });
page.on('response', r => { if (r.status() >= 400) bad.push(`${r.status()} ${r.url()}`); });
page.on('pageerror', e => bad.push(String(e)));
if (process.env.LAZY) await b.context.route('**/site/page.js', async r => { const q = await r.fetch(), t = await q.text(); await r.fulfill({ response: q, body: t.replace('id="vid" preload="auto"', 'id="vid" preload="none"') }); });
let n = 0;
const shot = name => page.screenshot({ path: join(dir, `${String(++n).padStart(2, '0')}-${name}.png`), scale: 'css' });
const tap = s => page.locator(s).first().click();
const files = async (click, f) => { const [c] = await Promise.all([page.waitForEvent('filechooser'), click()]); await c.setFiles(f); };
const settled = () => page.waitForFunction(() => !Q.list.length && !Q.busy && S.pv && S.pv.sig === S.data.timeline.sig, null, { timeout: 30000 });
const drawn = () => page.evaluate(() => { const c = document.querySelector('#pic'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let s = 0; for (let i = 0; i < d.length; i += 404) s += d[i]; return s; });
try {
  await page.goto(b.url + '');
  await page.waitForFunction(() => document.querySelector('#drop')?.onclick);
  await shot('first');
  await files(() => tap('#drop'), clip);
  page.evaluate(() => call('/api/settings', { pics: false })).catch(() => { });              // here the person brings the pictures. Those that the site puts in are in pictures.mjs
  await page.waitForFunction(() => window.S?.screen ?? (typeof S !== 'undefined' && S.screen), null, { timeout: 60000 }).catch(() => { });
  console.log('  engine ready', at());
  await page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'wait', null, { timeout: 60000 });
  console.log('  clip taken in', at());
  await page.waitForTimeout(1500);
  await shot('wait');
  await page.waitForSelector('#rows .row', { timeout: 90000 });
  console.log('  ready for review', at());
  await settled();
  await page.waitForFunction(() => document.querySelector('#capbox').style.opacity === '0', null, { timeout: 15000 }).catch(() => { });
  await shot('review');
  report('ready for review', true, await page.evaluate(() => `${S.data.doc.lines.length} lines`));

  // plays: the picture changes, and the time goes on
  const was = await drawn();
  await tap('#play');
  await page.waitForTimeout(2500);
  const now = await drawn(), time = await page.evaluate(() => [V.currentTime, V.paused]);
  await shot('playing');
  await tap('#play');
  report('the preview plays', !time[1] && time[0] > 1.5 && now !== was, `${time[0].toFixed(1)} s after 2.5 s`);
  if (process.env.STOP === 'review') throw 0;

  // a word is corrected
  const row = page.locator('#rows .row').nth(1), ta = row.locator('textarea');
  await ta.click();
  await ta.press('End');
  await ta.pressSequentially(' ותודה', { delay: 30 });
  await shot('typing');
  await settled();
  const there = await page.waitForFunction(() => /ותודה/.test(S.data.scene.layers.map(l => l.img).join()) && document.querySelector('#capbox').style.opacity === '0', null, { timeout: 8000 }).then(() => true, () => false);
  await shot('typed');
  report('a corrected word is in the drawn caption', there);

  // dividing and joining, with the buttons of a phone and with Enter
  const count = () => page.evaluate(() => live().length), had = await count();
  await ta.evaluate(x => x.setSelectionRange(9, 9));
  if (wide) await ta.press('Enter'); else await row.locator('[data-k=Enter]').click();
  await settled();
  report('one caption became two', await count() === had + 1);
  await page.locator('#rows .row').nth(2).locator('textarea').click();
  if (wide) { await page.keyboard.press('Home'); await page.keyboard.press('Backspace'); } else await page.locator('#rows .row').nth(2).locator('[data-k=Backspace]').click();
  await settled();
  report('and one again', await count() === had);
  await page.locator('#rows .row').nth(3).locator('.x').evaluate(x => x.click());
  await settled();
  report('a line went out', await count() === had - 1);
  await tap('[data-do=undo]');
  await settled();
  report('and came back', await count() === had);

  // a picture, an added clip and a melody
  if (picture) {
    await tap('[data-tab=pic]');
    await shot('pictures');
    await files(() => tap('.mom .slot'), picture);
    await page.waitForFunction(() => S.data.doc.broll.some(m => m.file), null, { timeout: 20000 });
    await tap('#addm');
    await shot('moment');
    await page.locator('#modal [data-line]:not([disabled])').nth(-3).click();
    await page.waitForFunction(() => S.data.doc.broll.length > 1 && !Q.list.length);
    await files(() => page.locator('.mom .slot:not(.full)').first().click(), extra);
    await page.waitForFunction(() => S.data.doc.broll.filter(m => m.file).length === 2, null, { timeout: 20000 });
    await settled();
    for (const k of [0, 1]) {
      await page.locator('.mom .say').nth(k).click();
      await page.waitForTimeout(1600);
      await page.evaluate(() => V.pause());
      await page.waitForTimeout(500);
      await shot('with-' + k);
    }
  }
  if (tune) {
    await tap('[data-tab=mus]');
    await files(() => tap('#m-add'), { name: 'ניגון שקט.mp3', mimeType: 'audio/mpeg', buffer: readFileSync(tune) });
    await page.waitForFunction(() => S.data.timeline.bed?.file && /bed/.test(S.sound), null, { timeout: 20000 });
    await page.waitForTimeout(700);
    await shot('melody');
    report('a melody', true, await page.evaluate(() => `${M.rows?.[0]?.name}, gain ${S.data.timeline.bed.gain.toFixed(2)}, plays: ${!V.paused}`));
    await page.evaluate(() => V.pause());
  }
  await tap('[data-tab=cov]');
  await page.waitForFunction(() => /blob:/.test(document.querySelector('#cst .photo')?.style.backgroundImage) && [...document.querySelectorAll('#cpics button')].every(x => /blob:/.test(x.style.backgroundImage)), null, { timeout: 20000 });
  await shot('cover');
  writeFileSync(join(dir, 'state.json'), JSON.stringify(await page.evaluate(() => S.data), null, 1));
  if (process.env.STOP === 'edit') throw 0;

  // the finished video
  console.log('  approved', at());
  const inside = code => page.evaluate(async code => (await import(new URL('site/page.js', location.href).href)).ask('py', { code: `import js; js.eval(${JSON.stringify(code)})` }), code);
  await inside('{ const P = VideoEncoder.prototype, real = P.configure; P.configure = function (c) { self.asked = c.bitrate; return real.call(this, c); }; } 0');
  await tap('#top [data-do=approve]');
  if (await page.locator('#modal #yes').isVisible().catch(() => false)) { await shot('asks'); await tap('#yes'); }
  await page.waitForFunction(() => S.screen === 'wait');
  await page.waitForTimeout(2500);
  await shot('making');
  const how = setInterval(() => page.evaluate(() => { const p = S.state.projects[0]; return `${p.status} ${p.stage} ${Math.round(100 * p.progress)}% ${S.screen}`; }).then(x => console.log('   ', at(), x), () => { }), 8000);
  await page.waitForFunction(() => { const p = S.state.projects[0]; if (p.status === 'error') throw new Error(p.error); return S.screen === 'done' && document.querySelector('#d-save').href; }, null, { timeout: 240000 }).finally(() => clearInterval(how));
  console.log('  finished', at());
  await page.waitForTimeout(800);
  await shot('done');
  for (const [id, f] of [['#d-save', 'out.mp4'], ['#d-cover', 'cover.jpg']]) { const [d] = await Promise.all([page.waitForEvent('download'), tap(id)]); await d.saveAs(join(dir, f)); console.log('  saved as', d.suggestedFilename()); }
  const probe = JSON.parse(spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=codec_name,width,height,nb_frames,duration', '-of', 'json', join(dir, 'out.mp4')], { encoding: 'utf8' }).stdout).streams;
  const total = await page.evaluate(() => S.data.timeline.total);
  report('the finished file', probe[0].width === 1080 && probe[0].height === 1920 && Math.abs(probe[0].duration - total) < 0.04 && Math.abs(probe[1].duration - total) < 0.04, `${total} s; ${probe.map(p => `${p.codec_name} ${p.duration}`).join(', ')}`);
  opening(join(dir, 'out.mp4'), join(dir, 'cover.jpg'));
  const asked = await inside('self.asked'), most = (asked + 192e3) * total / 8e6, top = wide ? 60 : 46;
  report('small enough: on Android no file above 50 MB can be shared. And no smaller than that', most <= top && asked === 1000 * Math.min(12000, Math.trunc(top * 8000 / total) - 200), `${asked / 1e6} Mbit a second, at most ${most.toFixed(1)} MB`);
  await tap('[data-do=home]');
  await page.waitForFunction(() => S.screen === 'home');
  await page.waitForTimeout(900);
  await shot('home');

  // everything is still there after the page is opened again
  await page.reload();
  await page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'home', null, { timeout: 60000 });
  await page.waitForTimeout(1200);
  await shot('again');
  report('still there after a reload', await page.evaluate(() => S.state.projects.length === 1 && S.state.projects[0].status === 'done'));
} catch (e) { if (e !== 0) { await shot('stopped').catch(() => { }); report('the path', false, String(e?.message ?? e).slice(0, 700)); } } finally {
  report('with pictures turned off nothing goes out', !out.length, out.slice(0, 5).join(' '));
  report('nothing is missing', !bad.length, bad.slice(0, 8).join(' | '));
  await b.close();
}
