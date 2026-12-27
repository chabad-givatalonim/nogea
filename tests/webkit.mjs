// The whole path in WebKit, the engine of Safari: node tests/webkit.mjs <folder for results> <clip> [private | <picture> <added clip> <melody>]
// It is WebKit as Linux has it: the same JavaScript, storage, canvas and rules as on an iPhone, but not Apple's own chips that read and write video.
// Needs: apt-get install webkit2gtk-driver gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly xvfb
import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { basename, join } from 'node:path';
import { opening, report, ROOT, serve } from './browser.mjs';

const [dir, clip, ...more] = process.argv.slice(2), how = more[0] === 'private' ? 'private' : '', given = { '/__clip': clip, ...(more.length === 3 && Object.fromEntries(more.map((f, i) => [`/__${['picture', 'extra', 'tune'][i]}`, f]))) }, BROWSER = '/usr/lib/x86_64-linux-gnu/webkit2gtk-4.1/MiniBrowser', t0 = Date.now(), screen = ':' + (100 + process.pid % 800);
mkdirSync(dir, { recursive: true });

// What the page does by itself, as a person would
async function drive() {
  const say = (kind, ...more) => fetch('/__say', { method: 'POST', body: JSON.stringify([kind, ...more]) }), wait = ms => new Promise(ok => setTimeout(ok, ms));
  const until = async (what, fn, ms = 240000) => { for (const end = Date.now() + ms; ;) { const v = await fn(); if (v) return v; if (Date.now() > end) throw new Error('waited for ' + what); await wait(150); } };
  const real = { warn: console.warn, error: console.error };
  for (const k of ['warn', 'error']) console[k] = (...a) => { real[k](...a); say('log', k + ': ' + a.join(' ').slice(0, 500)); };
  addEventListener('error', e => say('log', 'error: ' + e.message)); addEventListener('unhandledrejection', e => say('log', 'rejected: ' + String(e.reason?.stack ?? e.reason).slice(0, 500)));
  try {
    const got = await until('the list', () => typeof S !== 'undefined' && S.screen === 'home' && !document.querySelector('#load') || document.querySelector('.center h2')?.textContent);
    if (got !== true) throw new Error('the page says: ' + got);
    await say('ok', 'the editor opens');
    const file = async (at, name, type) => new File([await (await fetch(at)).blob()], name, { type }), touch = HTMLInputElement.prototype.click;
    let hand = null;                                            // what is chosen the next time that the page asks for a file
    HTMLInputElement.prototype.click = function () { if (this.type !== 'file' || !hand) return touch.call(this); Object.defineProperty(this, 'files', { value: [hand], configurable: true }); hand = null; this.dispatchEvent(new Event('change', { bubbles: true })); };
    uploadRaw([await file('/__clip', document.documentElement.dataset.clip, 'video/quicktime')]);
    call('/api/settings', { pics: false }).catch(() => { });              // no test reaches the free picture services
    if (document.documentElement.dataset.loud) setInterval(() => { const p = S.state?.projects[0]; say('log', `${p?.status} ${p?.stage} ${Math.round(100 * p?.progress)}%`); }, 2000);
    await until('the review', () => { const p = S.state.projects[0]; if (p?.status === 'error') throw new Error('it says: ' + p.error); return S.screen === 'edit' && S.pv && S.data.scene; });
    await wait(2500);
    await say('shot', 'review');
    await say('ok', 'ready for review', S.data.doc.lines.length + ' lines, ' + S.data.timeline.total + ' s');
    const pic = document.querySelector('#pic'), look = () => { const c = new OffscreenCanvas(60, 107).getContext('2d'); c.drawImage(pic, 0, 0, 60, 107); return c.getImageData(0, 0, 60, 107).data; }, one = look(), from = V.currentTime;
    await V.play().catch(e => say('log', 'play: ' + e));
    await wait(2000);
    V.pause();
    const two = look(), moved = two.reduce((n, v, i) => n + (Math.abs(v - one[i]) > 12), 0);
    await say(V.currentTime - from > 1.5 && moved > 40 ? 'ok' : 'bad', 'the preview plays', (V.currentTime - from).toFixed(2) + ' s, ' + moved + ' points changed');
    const ta = document.querySelectorAll('.row textarea')[1];
    ta.focus(); ta.value += ' ותודה'; ta.setSelectionRange(ta.value.length, ta.value.length); ta.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: 'ה' }));
    await wait(400); await flush();
    const drawn = await until('the caption', () => S.data.scene.layers.some(l => /ותודה/.test(l.img)) && document.querySelector('#capbox').style.opacity === '0', 9000).catch(() => false);
    ta.blur();
    await say('shot', 'typed');
    await say(drawn ? 'ok' : 'bad', 'a corrected word is in the drawn caption');
    const seek = document.querySelector('#seek');
    seek.value = S.pv.total - 0.7;
    for (const k of ['input', 'change']) seek.dispatchEvent(new Event(k, { bubbles: true }));
    await wait(3000);
    await say('shot', 'ending');
    if (document.documentElement.dataset.all) {
      const go = async t => { seek.value = t; for (const k of ['input', 'change']) seek.dispatchEvent(new Event(k, { bubbles: true })); await wait(2500); }, quiet = () => !Q.list.length && !Q.busy && S.pv?.sig === S.data.timeline.sig;
      tab('pic'); await wait(500);
      hand = await file('/__picture', 'desert.jpg', 'image/jpeg'); document.querySelector('.mom .slot').click();
      await until('the picture', () => S.data.doc.broll.some(m => m.file), 30000);
      document.querySelector('#addm').click(); await wait(500);
      [...document.querySelectorAll('#modal [data-line]:not([disabled])')].at(-2).click();
      await until('another moment', () => S.data.doc.broll.length > 1 && quiet(), 30000);
      hand = await file('/__extra', 'waves.mp4', 'video/mp4'); document.querySelector('.mom .slot:not(.full)').click();
      await until('the added clip', () => S.data.doc.broll.filter(m => m.file).length === 2 && quiet(), 40000);
      const rolls = S.data.scene.broll.toSorted((a, b) => a.start - b.start);
      await go(rolls[0].start + 0.6); await say('shot', 'first');
      await go(rolls[1].start + 0.6); await say('shot', 'second');
      await say('ok', 'a picture and an added clip', rolls.map(b => `${b.kind} ${b.start.toFixed(1)} to ${b.end.toFixed(1)}`).join(', '));
      tab('mus'); await wait(500);
      hand = await file('/__tune', 'tune.mp3', 'audio/mpeg'); document.querySelector('#m-add').click();
      await until('the melody', () => S.data.timeline.bed?.file && /bed/.test(S.sound), 60000);
      await wait(2500); V.pause();
      await say('shot', 'melody');
      await say(V.duration > 1 && !V.error ? 'ok' : 'bad', 'a melody', `gain ${S.data.timeline.bed.gain.toFixed(2)}, the sound is ${V.duration.toFixed(1)} s`);
    }
    tab('cov'); await wait(1500);
    await say('shot', 'cover');
    document.querySelector('#top [data-do=approve]').click(); await wait(600);
    document.querySelector('#modal #yes')?.click();
    const said = setInterval(() => { const p = S.state.projects[0]; say('log', `${p.status} ${p.stage} ${Math.round(100 * p.progress)}%`); }, 8000);
    await until('the finished video', () => { const p = S.state.projects[0]; if (p.status === 'error') throw new Error('it says: ' + p.error); return S.screen === 'done' && document.querySelector('#d-save').href; }, 400000).finally(() => clearInterval(said));
    await wait(1200);
    await say('shot', 'done');
    for (const [id, name] of [['#d-save', 'out.mp4'], ['#d-cover', 'cover.jpg']]) await fetch('/__file?' + name, { method: 'POST', body: await (await fetch(document.querySelector(id).href)).blob() });
    await say('ok', 'the video is made', S.data.timeline.total);
    if (document.documentElement.dataset.how !== 'private') {
      sessionStorage.again = 1;
      location.reload();
    } else await say('end');
  } catch (e) { await say('shot', 'stopped'); await say('bad', 'the path', String(e?.message ?? e)); await say('end'); }
}
async function later() {                                      // the page was opened again
  const say = (kind, ...more) => fetch('/__say', { method: 'POST', body: JSON.stringify([kind, ...more]) });
  for (let i = 0; i < 300 && !(typeof S !== 'undefined' && S.screen === 'done' && document.querySelector('#d-save')?.href); i++) await new Promise(ok => setTimeout(ok, 200));
  await new Promise(ok => setTimeout(ok, 800));
  await say('shot', 'again');
  await say(S.screen === 'done' && S.state.projects.length === 1 ? 'ok' : 'bad', 'still there after the page was opened again', S.screen);
  await say('end');
}

// The site as it is, and with it the clip, the hand that moves the page, and a place for its words
const site = await serve(), home = mkdtempSync(join(dir, 'home-')), shots = [];
let end;
const over = new Promise(ok => { end = ok; });
const grab = name => { const f = join(dir, `wk-${String(shots.length + 1).padStart(2, '0')}-${name}.png`); shots.push(f); spawnSync('ffmpeg', ['-v', 'error', '-y', '-f', 'x11grab', '-video_size', '780x1520', '-i', screen, '-frames:v', '1', f]); };
const server = createServer(async (q, r) => {
  const body = async () => { const b = []; for await (const p of q) b.push(p); return Buffer.concat(b); };
  if (q.url === '/__say') {
    const [kind, ...more] = JSON.parse(await body()), at = ((Date.now() - t0) / 1000).toFixed(1).padStart(6);
    if (kind === 'ok' || kind === 'bad') report(more[0], kind === 'ok', `${more.slice(1).join(' ')}  (${at.trim()} s)`); else if (kind === 'shot') grab(more[0]); else if (kind === 'end') end(); else console.log(at, more.join(' '));
    return r.end('{}');
  }
  if (q.url.startsWith('/__file?')) { writeFileSync(join(dir, q.url.split('?')[1]), await body()); return r.end('{}'); }
  if (given[q.url]) return r.end(readFileSync(given[q.url]));
  if (q.url === '/__phone') { r.writeHead(200, { 'content-type': 'text/html' }); return r.end('<!doctype html><body style="margin:0"><iframe src="/" allow="autoplay; screen-wake-lock" style="width:390px;height:760px;border:0;display:block"></iframe></body>'); }          // the window itself cannot be as narrow as a phone
  if (q.url === '/') {
    r.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache' });
    return r.end(readFileSync(join(ROOT, 'index.html'), 'utf8').replace('<html ', `<html data-clip="${basename(clip)}" data-how="${how}" ${more.length === 3 ? 'data-all="1" ' : ''}${process.env.LOUD ? 'data-loud="1" ' : ''}`).replace('</body>', `<script>${drive}\n${later}\n(sessionStorage.again ? later : drive)();</script></body>`));
  }
  const p = await fetch(site.url + q.url.slice(1), { headers: q.headers.range ? { range: q.headers.range } : {} }), h = Object.fromEntries(['content-type', 'content-range', 'accept-ranges', 'cache-control'].map(k => [k, p.headers.get(k)]).filter(x => x[1]));
  r.writeHead(p.status, h); r.end(Buffer.from(await p.arrayBuffer()));
});
await new Promise(ok => server.listen(0, '127.0.0.1', ok));

const env = { ...process.env, DISPLAY: screen, HOME: home, XDG_DATA_HOME: home + '/data', XDG_CACHE_HOME: home + '/cache', XDG_CONFIG_HOME: home + '/config', XDG_RUNTIME_DIR: home, GDK_SCALE: '2', LIBGL_ALWAYS_SOFTWARE: '1', WEBKIT_DISABLE_DMABUF_RENDERER: '1', NO_AT_BRIDGE: '1', LC_ALL: 'C.UTF-8', GST_PLUGIN_FEATURE_RANK: 'mpeg4vparse:NONE' };          // the media layer of Linux sometimes takes a sound for an old kind of film, and falls
for (const k of Object.keys(env)) if (/_proxy$/i.test(k)) delete env[k];
const x = spawn('Xvfb', [screen, '-screen', '0', '2048x1536x24'], { stdio: 'ignore' });
await new Promise(ok => setTimeout(ok, 1200));
// On Linux these are off at first. In Safari they are on. No AudioDecoder and no createWritable(): iPhones have had them only lately
const on = '--features=+AccessHandle,+FileSystem,+StorageAPI,+StorageAPIEstimate,+AllowWebGLInWorkers,-WebCodecsAudio,-FileSystemWritableStream';
const phone = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1';
const b = spawn('dbus-run-session', ['--', BROWSER, on, '--autoplay-policy=allow', '--user-agent=' + phone, ...(how === 'private' ? ['--private'] : []), '--full-screen', `http://127.0.0.1:${server.address().port}/__phone`], { env, stdio: process.env.LOUD ? 'inherit' : 'ignore', detached: true });
b.on('exit', c => { console.log('  the browser closed', c); end(); });
// The memory of the page: an iPhone closes a page that takes too much. The compiler of WebKit once took 2.5 GB here (tools/calm_ffmpeg.py)
let most = 0;
const scales = setInterval(() => {
  const all = new Map(spawnSync('ps', ['-eo', 'pid=,ppid=,rss=,args='], { encoding: 'utf8' }).stdout.trim().split('\n').map(l => { const [, p, up, kb, what] = /^\s*(\d+)\s+(\d+)\s+(\d+)\s+(.*)$/.exec(l); return [+p, { up: +up, kb: +kb, what }]; }));
  for (const [p, q] of all) if (/WebKitWebProcess/.test(q.what)) for (let k = p; k > 1; k = all.get(k)?.up) if (k === b.pid) { most = Math.max(most, q.kb / 1024); break; }
}, 1000);
await Promise.race([over, new Promise(ok => setTimeout(ok, 900000))]);
clearInterval(scales);
report('the memory of the page', most > 100 && most < 1500, `at most ${Math.round(most)} MB, with the libraries of the browser and with a decoder and an encoder that a phone has as chips`);
b.removeAllListeners('exit');
try { process.kill(-b.pid); } catch { /* already gone */ }
x.kill();
try {
  const p = JSON.parse(spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=codec_name,width,height,nb_frames,duration', '-of', 'json', join(dir, 'out.mp4')], { encoding: 'utf8' }).stdout).streams;
  report('the finished file', p[0].width === 1080 && p[0].height === 1920 && p[0].codec_name === 'h264' && p[1].codec_name === 'aac' && Math.abs(p[0].duration - p[1].duration) < 0.05, p.map(q => `${q.codec_name} ${q.duration} s, ${q.nb_frames}`).join('; '));
  opening(join(dir, 'out.mp4'), join(dir, 'cover.jpg'));
} catch (e) { report('the finished file', false, String(e)); }
await new Promise(ok => setTimeout(ok, 500));
rmSync(home, { recursive: true, force: true });
site.close(); server.close();
process.exit();
