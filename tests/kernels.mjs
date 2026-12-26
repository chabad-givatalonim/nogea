// The small machine-code loops of site/ear.js, each on its own, against plain JavaScript.   node tests/kernels.mjs
import { kernels } from '../site/ear.js';

const memory = new WebAssembly.Memory({ initial: 64 }), k = kernels(memory);
const f = new Float32Array(memory.buffer), i8 = new Int8Array(memory.buffer), i16 = new Int16Array(memory.buffer);
let seed = 5;
const rnd = () => { seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff; return seed / 0x7fffffff * 2 - 1; };
const fill = (p, n, s = 1) => { for (let i = 0; i < n; i++) f[(p >> 2) + i] = rnd() * s; };
const worst = (got, want) => got.reduce((m, v, i) => Math.max(m, Math.abs(v - want[i]) / Math.max(1e-3, Math.abs(want[i]))), 0);
let bad = 0;
const say = (name, e, top) => { const ok = e <= top; if (!ok) bad++; console.log(`${ok ? '✓' : '✗'} ${name}  largest relative error ${e.toExponential(1)}`); };

{ // quant: x * r -> 16-bit whole numbers of up to 12 bits, and the size of one step
  const n = 64, x = 1024, r = 2048, q = 4096; fill(x, n, 3); fill(r, n, 2);
  const step = k.quant(x, r, 4 * n, q), v = Array.from({ length: n }, (_, i) => f[(x >> 2) + i] * f[(r >> 2) + i]), top = Math.max(...v.map(Math.abs));
  say('quant: step', Math.abs(step - top / 4095) / (top / 4095), 1e-6);
  say('quant: values', Math.max(...v.map((a, i) => Math.abs(i16[(q >> 1) + i] - Math.round(a / (top / 4095))))), 1.01);
}
{ // dot: 4 rows of whole numbers over a panel of 8 outputs
  const I = 64, xs = 2 * I, x = 8192, w = 16384, y = 32768, sc = 40000, c = 41000, b = 42000;
  for (let i = 0; i < 4 * I; i++) i16[(x >> 1) + i] = Math.round(rnd() * 4095);
  for (let i = 0; i < 8 * I; i++) i8[w + i] = Math.round(rnd() * 127);
  fill(sc, 4, 0.01); fill(c, 8, 0.02); fill(b, 8, 1);
  k.dot(x, xs, w, w + 8 * I, y, 32, sc, c, b);
  const got = [], want = [];
  for (let t = 0; t < 4; t++) for (let o = 0; o < 8; o++) {
    let s = 0;
    for (let i = 0; i < I; i++) s += i16[(x >> 1) + t * I + i] * i8[w + (i >> 1) * 16 + o * 2 + (i & 1)];
    got.push(f[(y >> 2) + t * 8 + o]); want.push(s * f[(sc >> 2) + t] * f[(c >> 2) + o] + f[(b >> 2) + o]);
  }
  say('dot', worst(got, want), 1e-3);
}
{ // gem: 4 rows by 8 columns, ordinary numbers
  const n = 50, a = 50000, b = 60000, y = 70000; fill(a, 4 * n); fill(b, 8 * n);
  k.gem(a, 4 * n, b, b + 32 * n, y, 32);
  const got = [], want = [];
  for (let t = 0; t < 4; t++) for (let o = 0; o < 8; o++) { let s = 0; for (let i = 0; i < n; i++) s += f[(a >> 2) + t * n + i] * f[(b >> 2) + 8 * i + o]; got.push(f[(y >> 2) + t * 8 + o]); want.push(s); }
  say('gem', worst(got, want), 1e-3);
}
{ // soft: softmax in place
  const n = 40, p = 80000; fill(p, n, 12);
  const v = [...f.subarray(p >> 2, (p >> 2) + n)], m = Math.max(...v), e = v.map(x => Math.exp(x - m)), s = e.reduce((x, y) => x + y);
  k.soft(p, 4 * n);
  const got = [...f.subarray(p >> 2, (p >> 2) + n)];
  say('soft', got.reduce((q, x, i) => Math.max(q, Math.abs(x - e[i] / s)), 0), 1e-6);
}
{ // deep: one kernel per channel, 16 channels
  const K = 15, C = 32, x = 90000, w = 95008, y = 99008; fill(x, K * C); fill(w, K * C); fill(y, 16);
  const want = Array.from({ length: 16 }, (_, c) => { let s = f[(y >> 2) + c]; for (let i = 0; i < K; i++) s += f[(x >> 2) + i * C + c] * f[(w >> 2) + i * C + c]; return s; });
  k.deep(x, 4 * C, w, 4 * C, K, y);
  say('deep', worst([...f.subarray(y >> 2, (y >> 2) + 16)], want), 1e-3);
}
{ // rel: y += p0*e0 + p1*e1 + p2*e2 + p3*e3
  const n = 32, y = 110000, e = 111008, p = 119008, L = 64; fill(y, n); fill(e, 4 * L); fill(p, 4);
  const want = Array.from({ length: n }, (_, u) => { let s = f[(y >> 2) + u]; for (let j = 0; j < 4; j++) s += f[(p >> 2) + j] * f[(e >> 2) + j * L + u]; return s; });
  k.rel(y, 4 * n, e, 4 * L, p);
  say('rel', worst([...f.subarray(y >> 2, (y >> 2) + n)], want), 1e-3);
}
process.exitCode = bad ? 1 : 0;
