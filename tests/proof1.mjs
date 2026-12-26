// Proof 1: the engine in the browser gives what ordinary Python gives.
//   node tests/proof1.mjs <work folder that tests/native.py already ran on> [python]
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { ROOT, open, report, worker } from './browser.mjs';

const work = process.argv[2], python = process.argv[3] ?? 'python3', b64 = f => readFileSync(join(work, f)).toString('base64');
const WORDS = [{ t: 'יוסף', h: 0, g: 0 }, { t: 'עומד', h: 0, g: 0 }, { t: 'לפני', h: 0, g: 9 }, { t: 'המלך.', h: 1, g: 0 }];
const CODE = `
import json, time, hashlib, base64
from pathlib import Path
import builder, paint, brand, stage
took = {}
def timed(name, f):
    t = time.time(); r = f(); took[name] = round((time.time() - t) * 1000); return r
W = Path(WORK)
frames = int(json.loads((W / "islands.json").read_text())["dur"] * 30)
ana, doc = timed("build", lambda: builder.build(W, frames, [], "בדיקה", None))
with stage.Stage() as st:
    png, x, y = timed("caption", lambda: st.caption(json.loads(WORDS), 1315))
    timed("same letters again", lambda: st.caption(json.loads(WORDS), 1315))
import io, numpy as np
from PIL import Image
pix = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))
OUT = json.dumps({"ana": ana, "doc": doc, "at": [x, y], "shape": pix.shape, "pix": base64.b64encode(pix.tobytes()).decode(), "png": base64.b64encode(png).decode(), "took": took}, ensure_ascii=False)
`;
const head = w => `WORK = ${JSON.stringify(w)}\nWORDS = ${JSON.stringify(JSON.stringify(WORDS))}\n`;

const native = JSON.parse(execFileSync(python, ['-c', `import sys; sys.path.insert(0, ${JSON.stringify(join(ROOT, 'tests'))}); import native; native.engine(${JSON.stringify(join(work, '..'))})\n${head(work)}${CODE}\nprint(OUT)`], { maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim().split('\n').pop());

const b = await open();
try {
  const took = await worker(b, { sound: false });
  for (const f of ['env.npy', 'islands.json', 'asr.json'])
    await b.page.evaluate(([f, s]) => ask('put', { path: '/data/work/' + f, data: Uint8Array.from(atob(s), c => c.charCodeAt(0)) }), [f, b64(f)]);
  const web = JSON.parse(await b.page.evaluate(code => ask('py', { code }), head('/data/work') + CODE + '\nOUT'));
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c);
  const A = Buffer.from(native.pix, 'base64'), B = Buffer.from(web.pix, 'base64');
  let most = 0, off = 0;
  for (let i = 0; i < A.length; i++) { const d = Math.abs(A[i] - B[i]); if (d) off++; if (d > most) most = d; }
  report('captions, cuts, cover and texts are the same', same(native.doc, web.doc) && same(native.ana, web.ana), `${web.doc.lines.length} lines`);
  report('the drawn caption is the same', same(native.at, web.at) && same(native.shape, web.shape) && most <= 2, `${web.shape[1]}x${web.shape[0]}, ${off} of ${A.length} values differ, by ${most} at most`);
  if (process.env.SAVE) writeFileSync(process.env.SAVE, Buffer.from(web.png, 'base64'));
  console.log('  ordinary Python, ms:', JSON.stringify(native.took), '\n  in the browser, ms: ', JSON.stringify(web.took), '\n  start, ms:          ', JSON.stringify(took));
} finally { await b.close(); }
