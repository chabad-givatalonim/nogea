// Proof 4: the picture. A turned phone clip (tests/clip.py) goes in, a 1080x1920 video with sound comes out, and ordinary ffmpeg checks it:
// every frame is the one that the computer program would show at that moment, a flash meets its beep, and the colours stay.
//   node tests/proof4.mjs <folder for results> <clip> [python]
import { execFileSync, spawnSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { ROOT, open, report, worker } from './browser.mjs';

const [dir, clip, python = 'python3'] = process.argv.slice(2), name = basename(clip).replace(/\.\w+$/, '');
// Cuts as the engine writes them: [from, to) in frames, and for each one the zoom and the middle of the face
const S = { segs: [[0, 75], [100, 160], [201, 290]], plan: [[1, 0.5, 0.36], [1.1, 0.46, 0.4], [1, 0.5, 0.36]], layers: [], broll: [], anim: null };
const n = S.segs.reduce((s, [a, b]) => s + b - a, 0), kbps = 12000;

const b = await open();
let web;
try {
  await worker(b);
  await b.page.evaluate(() => { const i = document.createElement('input'); i.type = 'file'; i.id = 'f'; document.body.append(i); });
  await b.page.setInputFiles('#f', clip);
  web = await b.page.evaluate(async ({ S, kbps, n }) => {
    const file = document.getElementById('f').files[0], path = '/raw/1/' + file.name, took = {}, run = async (k, what, args) => { const t = performance.now(), r = await ask(what, args); took[k] = Math.round(performance.now() - t); return r; };
    await ask('lazy', { path, blob: file });
    const probe = await run('look', 'py', { code: `import json, media; json.dumps(media.probe(${JSON.stringify(path)}))` });
    // The sound: the same command as in media.make_master, then the same cuts, then the same AAC as in compose.render
    await run('sound', 'py', { code: `
import subprocess, numpy as np
from common import FFMPEG
subprocess.run([FFMPEG, "-i", ${JSON.stringify(path)}, "-map", "0:a:0", "-vn", "-af", "aresample=48000:async=1:first_pts=0", "-ac", "1", "-c:a", "pcm_s16le", "/data/p4/v.wav"], check=True)
x, sr = media.read_wav("/data/p4/v.wav")
media.write_wav("/data/p4/cut.wav", np.concatenate([x[a * 1600:b * 1600] for a, b in ${JSON.stringify(S.segs)}]), 48000)
subprocess.run([FFMPEG, "-i", "/data/p4/cut.wav", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-t", "%.4f" % (${n} / 30), "/data/p4/a.m4a"], check=True); 0` });
    const out = await run('video', 'record', { S, paths: [path], sound: '/data/p4/a.m4a', kbps, name: 'proof4.mp4' });
    const u = new Uint8Array(await out.arrayBuffer());
    let s = '';
    for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
    // The colours alone: flat areas, and what the conversion makes of them
    const V = await import('../site/video.js'), x = new OffscreenCanvas(1080, 1920).getContext('2d', { alpha: false }), colors = new V.Colors(x.canvas), list = [[200, 40, 40], [40, 170, 60], [40, 60, 200], [224, 172, 138], [128, 128, 128], [255, 255, 255], [0, 0, 0]];
    list.forEach(([r, g, b], i) => { x.fillStyle = `rgb(${r},${g},${b})`; x.fillRect(0, i * 240, 1080, 240); });
    colors.push(0);
    const f = colors.pop(), d = new Uint8Array(f.allocationSize());
    await f.copyTo(d);
    const flat = Math.max(...list.flatMap(([r, g, b], i) => { const y = .2126 * r + .7152 * g + .0722 * b, o = 1080 * 1920 + (i * 120 + 50) * 1080 + 500; return [d[(i * 240 + 100) * 1080 + 501] - 16 - 219 * y / 255, d[o] - 128 - 224 * (b - y) / 1.8556 / 255, d[o + 1] - 128 - 224 * (r - y) / 1.5748 / 255].map(Math.abs); }));
    // A browser that shows a film lighter on a canvas, as Safari does: the finished video still says what the clip said
    const P = OffscreenCanvasRenderingContext2D.prototype, real = P.drawImage, still = async () => {
      const x = new OffscreenCanvas(1080, 1920).getContext('2d', { alpha: false }), c = await V.colorsOf(x), clip = await V.open(file), feed = new V.Feed(clip, [1]);
      (await feed.next()).draw(x, 0, 0, clip.w, clip.h, 0, 0, 1080, 1920);
      c.push(0); c.pop().close(); await feed.close();
      return { curve: c.curve, data: c.data.slice(), seen: x.getImageData(0, 0, 1080, 1920).data };
    };
    const plain = await still();
    P.drawImage = function (pic, ...a) { real.call(this, pic, ...a); if (pic instanceof VideoFrame) { this.globalCompositeOperation = 'screen'; this.fillStyle = 'rgb(30,30,30)'; this.fillRect(...a.slice(-4)); this.globalCompositeOperation = 'source-over'; } };
    const light = await still(), apart = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += Math.abs(a[i] - b[i]); return +(s / a.length).toFixed(2); };
    P.drawImage = real;
    const mend = { none: plain.curve === null, light: apart(plain.seen, light.seen), left: apart(plain.data, light.data) };
    return { mend, probe: JSON.parse(probe), took, flat: +flat.toFixed(1), disk: out instanceof File, data: btoa(s) };
  }, { S, kbps, n });
} finally { await b.close(); }
const mp4 = join(dir, `${name}-out.mp4`);
writeFileSync(mp4, Buffer.from(web.data, 'base64'));

const r = spawnSync(python, [join(ROOT, 'tests/check4.py'), clip, mp4, JSON.stringify(S), JSON.stringify(web.probe)], { encoding: 'utf8', maxBuffer: 1e8 });
if (r.status) throw new Error(r.stderr);
const c = JSON.parse(r.stdout);
report('what is known about the clip', !Object.keys(c.probe).length, `${Object.keys(c.probe).length ? JSON.stringify(c.probe) + ' ' : ''}${web.probe.width}x${web.probe.height}, ${web.probe.fps} fps`);
report('the file', c.size === '1080x1920' && c.frames === n && c.fast && Math.abs(c.seconds - n / 30) < 0.03, `${c.size}, ${c.frames} frames, ${c.seconds} s, ${c.video} ${c.profile}, ${c.audio}, ${c.mbps} Mbps, starts to play at once: ${c.fast}`);
report('every frame is the right one', c.wrong === 0, `${n - c.wrong} of ${n}, against ffmpeg with the engine's own filter`);
report('picture and sound together', c.sync.length >= 5 && Math.max(...c.sync.map(Math.abs)) <= 5, `flash to beep, ms: ${c.sync.join(', ')}`);
// The conversion itself is exact (see web.flat). Deep colours may still move a little in the compression of the software encoder that a test browser has
report('colours before the compression', web.flat <= 1, `${web.flat} of 255 apart at most`);
report('a browser that shows films lighter', web.mend.none && web.mend.light > 8 && web.mend.left < 1, `${web.mend.light} of 255 lighter on the canvas, ${web.mend.left} in what is written; and here nothing is mended`);
report('colours in the file', c.color.skin <= 3 && c.color.gray <= 3 && Math.max(...Object.values(c.color)) <= 10 && c.tags === 'bt709/bt709/bt709/tv', `skin ${c.color.skin}, gray ${c.color.gray}, deep colours ${Math.max(...Object.values(c.color))} of 255, tagged ${c.tags}`);
console.log(`  ${(n / 30).toFixed(1)} s of video in ${(web.took.video / 1000).toFixed(1)} s; ms: ${JSON.stringify(web.took)}; written straight to the disk: ${web.disk}`);
