// Proof 2: the sound. ffmpeg in the browser, behind subprocess, gives what ordinary ffmpeg gives: same length, same loudness.
//   node tests/proof2.mjs <work folder that tests/native.py already ran on> [python]
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT, open, report, worker } from './browser.mjs';

const work = process.argv[2], python = process.argv[3] ?? 'python3';
const CODE = `
import json, time, shutil, subprocess
from pathlib import Path
import numpy as np
import audio, builder, cuts, media, music
from common import FFMPEG
took = {}
def timed(name, f):
    t = time.time(); r = f(); took[name] = round((time.time() - t) * 1000); return r
W = Path(WORK); T = W / "p2"; shutil.rmtree(T, ignore_errors=True); T.mkdir()
shutil.copyfile(W / "voice_raw.wav", T / "voice_raw.wav")
timed("clean voice", lambda: media.clean_voice(T))
clean, sr = media.read_wav(T / "voice_clean.wav")
isl = timed("speech map", lambda: builder.voice_map(T))
x16 = timed("16 kHz", lambda: media.resample16(T / "voice_raw.wav"))
segs = SEGS
lv = timed("final sound", lambda: audio.build(T, segs, isl, T / "voice.wav"))
fin, _ = media.read_wav(T / "voice.wav")
np.random.seed(3)          # a made-up melody: a few chords
t = np.arange(48000 * 20) / 48000
tune = sum(np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * t / d)) for f, d in ((220, 3), (277, 4), (330, 5))) * 0.2
media.write_wav(T / "tune.wav", np.stack([tune, tune], 1), 48000)
lb = timed("final sound with a melody", lambda: audio.build(T, segs, isl, T / "both.wav", bed=(T / "tune.wav", 0.1)))
def aac():
    r = subprocess.run([str(FFMPEG), "-y", "-v", "error", "-i", str(T / "voice.wav"), "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(T / "voice.m4a")], stderr=subprocess.PIPE)
    assert not r.returncode, r.stderr
timed("AAC", aac)
la = timed("measure AAC", lambda: audio.measure(T / "voice.m4a"))
info = media.probe(T / "voice.m4a")
OUT = json.dumps({"clean": [len(clean), sr, float(np.sqrt((clean ** 2).mean()))], "islands": isl, "x16": len(x16), "final": [len(fin), lv], "bed": lb, "aac": [la, info["duration"], info["has_audio"]], "took": took})
`;
const doc = JSON.parse(readFileSync(join(work, 'native.json')))[1];
const segs = [];
for (const l of doc.lines.filter(l => !l.cut)) {          // what stays, in frames
  const a = Math.floor(l.a * 30) - 3, b = Math.ceil(l.b * 30) + 3, last = segs.at(-1);
  if (last && a - last[1] < 9) last[1] = Math.max(last[1], b); else segs.push([a, b]);
}
const head = w => `WORK = ${JSON.stringify(w)}\nSEGS = ${JSON.stringify(segs)}\n`;
const native = JSON.parse(execFileSync(python, ['-c', `import sys; sys.path.insert(0, ${JSON.stringify(join(ROOT, 'tests'))}); import native; native.engine(${JSON.stringify(join(work, '..'))})\n${head(work)}${CODE}\nprint(OUT)`], { maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim().split('\n').pop());

const b = await open();
try {
  const took = await worker(b);
  await b.page.evaluate(s => ask('put', { path: '/data/work/voice_raw.wav', data: Uint8Array.from(atob(s), c => c.charCodeAt(0)) }), readFileSync(join(work, 'voice_raw.wav')).toString('base64'));
  const web = JSON.parse(await b.page.evaluate(code => ask('py', { code }), head('/data/work') + CODE + '\nOUT'));
  const near = (a, c, d) => Math.abs(a - c) <= d, want = segs.reduce((n, [a, c]) => n + c - a, 0) * 1600;
  report('cleaned voice: length and level', web.clean[0] === native.clean[0] && near(web.clean[2] / native.clean[2], 1, 0.02), `${web.clean[0]} samples, level ${(20 * Math.log10(web.clean[2] / native.clean[2])).toFixed(2)} dB apart`);
  report('speech map', web.islands.length === native.islands.length && web.islands.every((q, i) => near(q[0], native.islands[i][0], 0.03) && near(q[1], native.islands[i][1], 0.03)), `${web.islands.length} parts`);
  report('sound for the transcription', web.x16 === native.x16, `${web.x16} samples`);
  report('final sound: exact length', web.final[0] === want && native.final[0] === want, `${(want / 48000).toFixed(3)} s`);
  report('final sound: loudness', near(web.final[1].lufs, native.final[1].lufs, 0.2) && near(web.final[1].lufs, -14, 0.4) && web.final[1].peak < -1, `${web.final[1].lufs} LUFS, peak ${web.final[1].peak} (ordinary: ${native.final[1].lufs}, ${native.final[1].peak})`);
  report('with a melody: loudness', near(web.bed.lufs, native.bed.lufs, 0.2), `${web.bed.lufs} LUFS (ordinary: ${native.bed.lufs})`);
  report('AAC: length and loudness', near(web.aac[1], native.aac[1], 0.03) && near(web.aac[0].lufs, native.aac[0].lufs, 0.2), `${web.aac[1]} s, ${web.aac[0].lufs} LUFS`);
  console.log('  ordinary Python, ms:', JSON.stringify(native.took), '\n  in the browser, ms: ', JSON.stringify(web.took), '\n  start, ms:          ', JSON.stringify(took));
} finally { await b.close(); }
