// Proof 3: the transcription. The network of site/ear.js against source/engine/ear.py, then the words, and the time for a minute of speech.
//   node tests/proof3.mjs <work folder that tests/native.py already ran on> [python]
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT, open, report, worker } from './browser.mjs';

const work = process.argv[2], python = process.argv[3] ?? 'python3', b64 = f => readFileSync(join(work, f)).toString('base64');
// What the ordinary network gives for the second window of the talk
execFileSync(python, ['-c', `
import sys; sys.path.insert(0, ${JSON.stringify(join(ROOT, 'tests'))}); import native; native.engine(${JSON.stringify(join(work, '..'))})
import numpy as np, ear, w_ear
from common import KIT
from media import resample16
from pathlib import Path
W = Path(${JSON.stringify(work)})
x = resample16(W / "voice_raw.wav"); a, b = w_ear.windows(x)[1]
f = ear.fbank(np.concatenate([np.zeros(int(ear.HEAD * ear.SR), np.float32), x[a:b], np.zeros(int(ear.TAIL * ear.SR), np.float32)]))
f.astype("<f4").tofile(W / "p3.in"); ear.Net(ear.load(KIT / "ear.bin")[0]).run(f).astype("<f4").tofile(W / "p3.out")`], { stdio: ['ignore', 'ignore', 'inherit'] });

const b = await open();
try {
  const [engine, ear] = [await worker(b), await worker(b, { role: 'ear' }, 'hear')];
  // the encoder
  const net = await b.page.evaluate(async ([i, o]) => {
    const F = s => { const u = Uint8Array.from(atob(s), c => c.charCodeAt(0)); return new Float32Array(u.buffer); }, want = F(o);
    const got = await hear('network', { f: F(i) });
    let s = 0, q = 0, top = 0;
    for (let k = 0; k < want.length; k++) { const e = got[k] - want[k]; s += e * e; q += want[k] ** 2; top = Math.max(top, Math.abs(e)); }
    return { same: got.length === want.length, rms: Math.sqrt(s / q), top };
  }, [b64('p3.in'), b64('p3.out')]);
  report('the network', net.same && net.rms < 0.005, `differs by ${(100 * net.rms).toFixed(3)}% of the signal`);
  // the words, the way the site does it: the engine's worker makes the 16 kHz sound, the other one listens
  const web = await b.page.evaluate(async ([wav, env, isl]) => {
    const U = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
    await ask('put', { path: '/data/work/voice_raw.wav', data: U(wav) });
    await ask('py', { code: 'import media; from pathlib import Path; media.resample16("/data/work/voice_raw.wav").tofile("/data/work/voice16.f32")' });
    const x = await ask('get', { path: '/data/work/voice16.f32' }), t = performance.now();
    const r = await hear('listen', { files: { 'voice16.f32': x, 'env.npy': U(env), 'islands.json': U(isl) } });
    return { ms: performance.now() - t, seconds: x.length / 4 / 16000, asr: JSON.parse(new TextDecoder().decode(r['asr.json'])), npz: r['ear.npz'].length };
  }, [b64('voice_raw.wav'), b64('env.npy'), b64('islands.json')]);
  const want = JSON.parse(readFileSync(join(work, 'asr.json'))), A = want.islands.flatMap(i => i.words), B = web.asr.islands.flatMap(i => i.words);
  report('the words', A.map(w => w.t).join(' ') === B.map(w => w.t).join(' '), `${B.length} words`);
  const off = Math.max(...A.map((w, i) => Math.max(Math.abs(w.a - B[i]?.a), Math.abs(w.b - B[i]?.b))));
  report('their times', off <= 0.041, `${(1000 * off).toFixed(0)} ms apart at most`);
  report('doubts and suggestions', JSON.stringify(A.map(w => [w.alt, w.near, w.fix, w.sure])) === JSON.stringify(B.map(w => [w.alt, w.near, w.fix, w.sure])));
  console.log(`  ${web.seconds.toFixed(1)} s of sound in ${(web.ms / 1000).toFixed(1)} s; network, second look, the rest: ${web.asr.took} (ordinary Python: ${want.took})`);
  console.log('  start of the transcriber, ms:', JSON.stringify(ear));
  if (process.env.LOUD) console.log(B.map(w => w.t).join(' '));
} finally { await b.close(); }
