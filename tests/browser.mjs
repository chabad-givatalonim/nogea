// A small server for this folder and a headless Chrome for the tests. SITE=https://…/: the site that is on the air, in place of this folder.
import { spawnSync } from 'node:child_process';
import { createReadStream, statSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { dirname, extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm', '.png': 'image/png', '.svg': 'image/svg+xml', '.ttf': 'font/ttf', '.mp4': 'video/mp4', '.wav': 'audio/wav' };

export function serve(port = 0, extra = {}) {
  const s = createServer((q, r) => {
    const path = decodeURIComponent(new URL(q.url, 'http://x').pathname);
    let f = extra[path] ?? join(ROOT, normalize(path));
    try {
      if (statSync(f).isDirectory()) f = join(f, 'index.html');
      const size = statSync(f).size, m = /bytes=(\d+)-(\d*)/.exec(q.headers.range ?? '');
      const a = m ? +m[1] : 0, b = m && m[2] ? +m[2] : size - 1;
      r.writeHead(m ? 206 : 200, { 'content-type': TYPES[extname(f)] ?? 'application/octet-stream', 'content-length': b - a + 1, 'accept-ranges': 'bytes', 'cache-control': 'no-cache', ...(m && { 'content-range': `bytes ${a}-${b}/${size}` }) });
      createReadStream(f, { start: a, end: b }).pipe(r);
    } catch { r.writeHead(404).end('not here'); }
  });
  return new Promise(ok => s.listen(port, () => ok({ url: `http://localhost:${s.address().port}/`, close: () => s.close() })));
}

export async function open({ page: opts = {}, extra } = {}) {
  const { chromium } = createRequire(import.meta.url)('playwright');
  // No test reaches the free picture services: for the browser there is nothing out there. What they answer is made up in pictures.mjs
  const far = process.env.SITE ? [] : ['--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost'];
  const server = await serve(0, extra), chrome = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required', ...far], env: { ...process.env, LC_ALL: 'C.UTF-8' } });
  const context = await chrome.newContext(opts), page = await context.newPage();
  page.on('console', m => (m.type() === 'error' || process.env.LOUD) && console.log('  [page]', m.text().slice(0, 600)));
  page.on('pageerror', e => console.log('  [page error]', String(e).slice(0, 600)));
  return { page, context, url: process.env.SITE ?? server.url, close: async () => { await chrome.close(); server.close(); } };
}

// A worker of the site in an empty page, and ask(do, args) that waits for its answer. name: more than one worker on the same page
export async function worker(b, start = {}, name = 'ask') {
  if (!b.page.url().startsWith(b.url)) await b.page.goto(b.url + 'tests/blank.html');
  return b.page.evaluate(async ([start, name]) => {
    const w = new Worker('../site/worker.js', { type: 'module' }), wait = new Map();
    let n = 0;
    w.onerror = e => console.error('worker: ' + (e.message || 'did not load'));
    w.onmessage = ({ data: d }) => { const f = wait.get(d.id); if (f) { wait.delete(d.id); 'error' in d ? f[1](new Error(d.error)) : f[0](d.ok); } };
    window[name] = (what, args) => new Promise((ok, no) => { wait.set(++n, [ok, no]); w.postMessage({ id: n, do: what, args }); });
    return window[name]('start', start);
  }, [start, name]);
}

/** The cover is the first frame of a finished video, and only the first one. Both that frame and the next one stand by themselves (key frames), so both are sharp */
export function opening(video, cover) {
  const run = (what, ...a) => spawnSync(what, ['-v', 'error', ...a], { maxBuffer: 1e8 }).stdout, raw = (f, n, matrix) => run('ffmpeg', '-i', f, '-frames:v', n, '-vf', `scale=270:480:flags=area${matrix},format=rgb24`, '-f', 'rawvideo', '-');
  const c = raw(cover, 1, ''), v = raw(video, 2, ':in_color_matrix=bt709:out_range=pc'), size = 270 * 480 * 3, far = at => { let s = 0; for (let i = 0; i < size; i++) s += Math.abs(v[at + i] - c[i]); return s / size; };
  const keys = run('ffprobe', '-select_streams', 'v', '-show_entries', 'packet=flags', '-read_intervals', '%+#3', '-of', 'csv=p=0', video).toString().trim().split('\n').map(f => f.startsWith('K'));
  report('the cover is the first frame, and only that one', v.length === 2 * size && far(0) < 5 && far(size) > 2 * far(0) + 2 && keys[0] && keys[1], `${far(0).toFixed(1)} from the cover, the next one ${far(size).toFixed(1)}, key frames: ${keys.slice(0, 3)}`);
}

export const report = (name, ok, more = '') => { console.log(`${ok ? '✓' : '✗'} ${name}${more ? '  ' + more : ''}`); if (!ok) process.exitCode = 1; };
