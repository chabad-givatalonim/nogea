// Quick checks without a browser: node tests/static.mjs
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { ROOT, report } from './browser.mjs';

const read = f => readFileSync(join(ROOT, f), 'utf8'), app = read('source/web/app.js'), worker = read('site/worker.js');
const walk = d => readdirSync(join(ROOT, d)).sort().flatMap(f => statSync(join(ROOT, d, f)).isDirectory() ? walk(`${d}/${f}`) : [`${d}/${f}`]);

// 1. The wording table of site/page.js still meets the words of the computer's screen
const say = new Function('return [' + /export const SAY = \[([\s\S]*?)\n\];/.exec(read('site/page.js'))[1] + '\n]')();
const gone = say.map(([from, , fixed]) => fixed ?? from).filter(w => !app.includes(w));
report('every replaced sentence is still in app.js', !gone.length, gone.join(' | ') || `${say.length} sentences`);

// 2. The big files are kept on the device under a name that is made of what is in them
const kept = [...walk('lib').filter(f => !f.endsWith('.txt')), ...new Function('return ' + /const ASSETS = (\[[^\]]*\])/.exec(worker)[1])().map(f => 'source/assets/' + f)], h = createHash('sha1');
for (const f of kept) h.update(f).update(readFileSync(join(ROOT, f)));
const name = 'nogea-' + h.digest('hex').slice(0, 8), now = /const LIB = '([^']+)'/.exec(worker)[1];
report('the name of the kept files', name === now, name === now ? now : `site/worker.js should say LIB = '${name}' and not '${now}'`);

// 3. The size of the first visit, for the progress bar
const lists = /const MODULES = \[[\s\S]*?const ASSETS = \[[^\]]*\];/.exec(worker)[0], { ENGINE, ASSETS } = new Function(lists.replace(/^\/\/.*$/gm, '') + '; return { ENGINE, ASSETS };')();
const size = [...ENGINE.map(f => 'source/engine/' + f), ...ASSETS.map(f => 'source/assets/' + f), 'site/site.py', 'lib/ear/ear.bin', 'lib/ffmpeg/ffmpeg-core.wasm.gz', ...['numpy', 'pillow'].map(k => kept.find(f => f.includes(`pyodide/${k}-`))), 'lib/pyodide/pyodide.asm.wasm', 'lib/pyodide/python_stdlib.zip', 'lib/pyodide/pyodide-lock.json'].reduce((s, f) => s + statSync(join(ROOT, f)).size, 0);
const whole = +/WHOLE = ([\de.]+)/.exec(read('site/page.js'))[1];
report('the progress bar', Math.abs(size / whole - 1) < 0.04, `${(size / 1e6).toFixed(1)} MB, the bar expects ${whole / 1e6}`);

// 3b. No function of ffmpeg is so long that Safari chokes on it (tools/calm_ffmpeg.py)
const wasm = gunzipSync(readFileSync(join(ROOT, 'lib/ffmpeg/ffmpeg-core.wasm.gz'))), long = [];
let p = 8;
const number = () => { let n = 0, s = 0, b; do { b = wasm[p++]; n |= (b & 127) << s; s += 7; } while (b & 128); return n; };
while (p < wasm.length) { const kind = wasm[p++], end = number() + p; if (kind === 10) for (let n = number(); n--;) { const s = number(); if (s >= 30000 && s <= 100000) long.push(s); p += s; } p = end; }
report('ffmpeg is calm in Safari', !long.length, `${long.length} functions of 30,000 to 100,000 bytes`);

// 4. Nothing private and nothing foreign: no address of another site in what the page loads
const ours = [...walk('site').filter(f => /\.(js|css|py)$/.test(f)), 'index.html'], foreign = ours.flatMap(f => [...read(f).matchAll(/https?:\/\/(?!localhost|www\.w3\.org)[^\s'"`)<>]+/g)].map(m => `${f}: ${m[0]}`));
report('no address of another site in the site itself', !foreign.length, foreign.join(' | ') || 'none');

// 5. The page of credits: every file that it leads to is here
const credits = read('credits/index.html'), links = [...credits.matchAll(/(?:href|url\()="?([^"):#]+)"/g)].map(m => m[1]).filter(h => !/^https?/.test(h)), lost = links.filter(h => !existsSync(join(ROOT, 'credits', h)));
report('the page of credits', links.length > 9 && !lost.length, lost.join(' | ') || `${links.length} files`);

// 6. The shelf of ready pictures (tools/shelf.py): every picture of the list is here with its small copy, and nothing else lies there
const list = JSON.parse(read('shelf/shelf.json')), ready = Object.entries(list).filter(([k]) => k !== 'gone').flatMap(([, f]) => f), lies = walk('shelf').filter(f => !f.endsWith('shelf.json'));
const should = ready.flatMap(f => ['shelf/' + f, 'shelf/small/' + f]), odd = [...should.filter(f => !lies.includes(f)), ...lies.filter(f => !should.includes(f)), ...lies.filter(f => statSync(join(ROOT, f)).size > (f.includes('/small/') ? 4e4 : 9e5))];
report('the shelf of ready pictures', !odd.length, odd.join(' | ') || `${ready.length} pictures for ${Object.keys(list).filter(k => k !== 'gone').length} ideas, ${(lies.reduce((a, f) => a + statSync(join(ROOT, f)).size, 0) / 1e6).toFixed(1)} MB`);
