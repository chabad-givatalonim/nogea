// The notes for improvement on the site: they stay in this browser, go out together as one message, and nothing is sent by itself. Also the small windows of the first screen.
//   node tests/notes.mjs <folder for results>
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { open, report } from './browser.mjs';

const dir = process.argv[2];
mkdirSync(dir, { recursive: true });
const b = await open({ page: { viewport: { width: 390, height: 760 }, isMobile: true, hasTouch: true } }), { page } = b, out = [];
b.context.on('request', r => { if (!r.url().startsWith(b.url) && !/^(blob|data):/.test(r.url())) out.push(r.url()); });
await page.addInitScript(() => { window.shared = []; navigator.share = async x => { window.shared.push(x); }; Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.copied = t; } } }); });
const home = () => page.waitForFunction(() => typeof S !== 'undefined' && S.screen === 'home' && !document.querySelector('#load'), null, { timeout: 60000 });
const shot = k => page.screenshot({ path: join(dir, k + '.png') }), press = t => page.locator('#top .btn', { hasText: t }).click();
const add = async (text, places) => {
  await page.locator('#n-text').fill(text);
  for (const [k, on] of Object.entries(places)) if ((await page.locator(`#n-to [data-k=${k}]`).getAttribute('aria-pressed') === 'true') !== on) await page.locator(`#n-to [data-k=${k}]`).click();
  await page.locator('#n-add').click();
  await page.waitForFunction(t => [...document.querySelectorAll('#n-list textarea')].some(x => x.value === t), text);
};
try {
  await page.goto(b.url);
  await home();
  await press('הערות לשיפור');
  await page.locator('#n-text').waitFor();
  await add('הכתוביות קטנות מדי בטלפון', { app: false, skill: false, web: true });
  await shot('notes');
  await page.reload();
  await home();
  await press('הערות לשיפור');
  await page.waitForFunction(() => document.querySelectorAll('#n-list [data-n]').length === 1);
  report('a note stays after the page is opened again', true, await page.locator('#n-list [data-n] textarea').inputValue());
  await page.locator('#modal .foot .btn.main').click();
  await page.locator('#n-out textarea').waitFor();
  await shot('sent');
  const one = await page.evaluate(() => ({ text: document.querySelector('#n-out textarea').value, link: document.querySelector('#n-out a')?.href, shared: shared.length }));
  report('for the site only: a message, and a link that opens a conversation about this repository with everything in it', /1\. \[רק האתר\] הכתוביות/.test(one.text) && decodeURIComponent(one.link).includes('repositories=chabad-givatalonim/nogea') && decodeURIComponent(one.link).includes('הכתוביות קטנות'), '\n' + one.text);
  await add('להוסיף מנגינה אחרי הסוף', { app: true, skill: true, web: true });
  await page.locator('#modal .foot .btn.main').click();
  await page.waitForFunction(() => shared.length === 1);
  const all = await page.evaluate(() => shared[0].text);
  report('for all three: the share sheet of the phone, with where each thing is', /המערכת במחשב/.test(all) && /הסקיל לצ'אט/.test(all) && /CLAUDE\.md/.test(all), '\n' + all);
  await page.evaluate(() => closeModal());
  for (const [t, k] of [['המילון שלי', 'dict'], ['הגדרות', 'settings'], ['לוגו ופרטים', 'brand']]) { await press(t); await page.waitForTimeout(500); await shot(k); if (k === 'brand') report('nothing was changed on this device, and the window does not say so', !await page.locator('#b-own').isVisible()); await page.evaluate(() => closeModal()); }
  const pics = await page.evaluate(() => S.state.settings);
  report('pictures from the internet stay off, and every video waits for a look', pics.pics === false && pics.mode === 'review', JSON.stringify(pics));
  report('nothing went out by itself', !out.length, out.join(' '));
} catch (e) { report('stopped', false, String(e.stack ?? e).split('\n').slice(0, 3).join(' ')); await shot('stopped').catch(() => {}); }
await b.close();
