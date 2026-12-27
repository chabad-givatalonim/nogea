// Quick checks without a browser: node tests/static.mjs
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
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

// 4. Nothing private and nothing foreign: no address of another site in what the page loads
const ours = [...walk('site').filter(f => /\.(js|css|py)$/.test(f)), 'index.html'], foreign = ours.flatMap(f => [...read(f).matchAll(/https?:\/\/(?!localhost|www\.w3\.org)[^\s'"`)<>]+/g)].map(m => `${f}: ${m[0]}`));
report('addresses of other sites in the site itself: only GitHub, and only in the management window', foreign.every(x => /^site\/manage\.js: https:\/\/(api\.)?github\.com\//.test(x)), foreign.join(' | ') || 'none');

// 5. The page of credits: every file that it leads to is here
const credits = read('credits/index.html'), links = [...credits.matchAll(/(?:href|url\()="?([^"):#]+)"/g)].map(m => m[1]).filter(h => !/^https?/.test(h)), lost = links.filter(h => !existsSync(join(ROOT, 'credits', h)));
report('the page of credits', links.length > 9 && !lost.length, lost.join(' | ') || `${links.length} files`);
