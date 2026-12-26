// תמלול עברי שלם בתוך הדפדפן, בלי שרת. אותה רשת ואותו קובץ כמו ear.py ו-hear.py של המערכת.
// המודל: ivrit-ai/zipformer2-66m-streaming-he (CC BY 4.0), מכווץ. החשבון הכבד רץ ב-WebAssembly.
import { norm, rate } from './he.js';

export const SR = 16000, HEAD = 0.32, TAIL = 0.5, STEP = 0.04;
const LAYERS = [2, 2, 3, 4, 3, 2], DIMS = [192, 256, 384, 512, 384, 256], HEADS = [4, 4, 4, 8, 4, 4];
const KERN = [31, 31, 15, 15, 15, 31], DOWN = [1, 2, 4, 8, 4, 2], QD = 32, PD = 4, POS = 48;
const up = (n, m) => Math.ceil(n / m) * m;

// ---------- הלולאות הפנימיות, בקוד מכונה של הדפדפן ----------
function kernels(memory) {
  const U = n => { const o = []; do { let b = n & 127; n >>>= 7; if (n) b |= 128; o.push(b); } while (n); return o; };
  const Z = n => { const o = []; for (;;) { const b = n & 127; n >>= 7; if ((n === 0 && !(b & 64)) || (n === -1 && (b & 64))) { o.push(b); return o; } o.push(b | 128); } };
  const T = { i: 0x7f, f: 0x7d, v: 0x7b }, vec = a => [...U(a.length), ...a.flat()], sized = a => [...U(a.length), ...a];
  const fns = [];
  const fn = (name, params, res, locals, body) => {              // params / locals: "שם:סוג שם:סוג"
    const P = params.split(' ').map(s => s.split(':')), L = locals.split(' ').filter(Boolean).map(s => s.split(':'));
    const at = Object.fromEntries([...P, ...L].map((q, i) => [q[0], i]));
    const get = n => [0x20, at[n]], set = (n, v) => [...v, 0x21, at[n]];
    fns.push({ name, type: [0x60, ...vec(P.map(q => [T[q[1]]])), ...vec(res.split('').map(q => [T[q]]))], code: [...vec(L.map(q => [1, T[q[1]]])), ...body(get, set), 0x0b] });
  };
  const S = (op, ...a) => [...a.flat(), 0xfd, ...U(op)];
  const ld = (p, o = 0) => [...p, 0xfd, 0x00, 0, ...U(o)], spl = (p, o = 0) => [...p, 0xfd, 0x09, 0, ...U(o)], st = (p, v, o = 0) => [...p, ...v, 0xfd, 0x0b, 0, ...U(o)];
  const ci = n => [0x41, ...Z(n)], cf = x => [0x43, ...new Uint8Array(new Float32Array([x]).buffer)], add = (a, b) => [...a, ...b, 0x6a], less = (a, b) => [...a, ...b, 0x49];
  const loop = (body, more) => [0x03, 0x40, ...body, ...more, 0x0d, 0x00, 0x0b];
  const fsplat = v => S(0x13, v), isplat = v => S(0x11, v), fadd = (a, b) => S(0xe4, a, b), fsub = (a, b) => S(0xe5, a, b), fmul = (a, b) => S(0xe6, a, b), fmax = (a, b) => S(0xe9, a, b);
  const lane = (v, k) => [...v, 0xfd, 0x1f, k], R4 = [0, 1, 2, 3];

  // ארבע שורות מעוגלות על שמונה עמודות של משקולות: y = x · w, ואז קנה המידה והתוספת הקבועה
  fn('dot', 'x:i xs:i w:i end:i y:i ys:i k:i c:i b:i', '', 'x1:i x2:i x3:i lo:v hi:v q:v ' + R4.map(r => `a${r}:v b${r}:v`).join(' '), (g, s) => {
    const X = ['x', 'x1', 'x2', 'x3'];
    return [...s('x1', add(g('x'), g('xs'))), ...s('x2', add(g('x1'), g('xs'))), ...s('x3', add(g('x2'), g('xs'))),
      ...loop([...s('q', ld(g('w'))), ...s('lo', S(0x87, g('q'))), ...s('hi', S(0x88, g('q'))),
        ...R4.flatMap(r => [...s('q', spl(g(X[r]))), ...s('a' + r, S(0xae, g('a' + r), S(0xba, g('q'), g('lo')))), ...s('b' + r, S(0xae, g('b' + r), S(0xba, g('q'), g('hi')))), ...s(X[r], add(g(X[r]), ci(4)))]),
        ...s('w', add(g('w'), ci(16)))], less(g('w'), g('end'))),
      ...R4.flatMap(r => [...s('q', spl(g('k'), 4 * r)), ...st(g('y'), fadd(fmul(fmul(S(0xfa, g('a' + r)), g('q')), ld(g('c'))), ld(g('b')))),
        ...st(g('y'), fadd(fmul(fmul(S(0xfa, g('b' + r)), g('q')), ld(g('c'), 16)), ld(g('b'), 16)), 16), ...s('y', add(g('y'), g('ys')))])];
  });
  // כפל מטריצות רגיל: ארבע שורות על שמונה עמודות
  fn('gem', 'a:i as:i b:i end:i y:i ys:i', '', 'a1:i a2:i a3:i lo:v hi:v q:v ' + R4.map(r => `u${r}:v v${r}:v`).join(' '), (g, s) => {
    const X = ['a', 'a1', 'a2', 'a3'];
    return [...s('a1', add(g('a'), g('as'))), ...s('a2', add(g('a1'), g('as'))), ...s('a3', add(g('a2'), g('as'))),
      ...loop([...s('lo', ld(g('b'))), ...s('hi', ld(g('b'), 16)),
        ...R4.flatMap(r => [...s('q', spl(g(X[r]))), ...s('u' + r, fadd(g('u' + r), fmul(g('q'), g('lo')))), ...s('v' + r, fadd(g('v' + r), fmul(g('q'), g('hi')))), ...s(X[r], add(g(X[r]), ci(4)))]),
        ...s('b', add(g('b'), ci(32)))], less(g('b'), g('end'))),
      ...R4.flatMap(r => [...st(g('y'), g('u' + r)), ...st(g('y'), g('v' + r), 16), ...s('y', add(g('y'), g('ys')))])];
  });
  // שורה -> הסתברויות (softmax) במקום. n = בתים
  fn('soft', 'p:i n:i', '', 'i:i end:i m:v z:v q:v sum:v top:f', (g, s) => {
    const poly = [0.000154035304, 0.00133335581, 0.00961812911, 0.0555041087, 0.240226507, 0.693147181, 1].map(c => fsplat(cf(c)));
    const across = (v, op) => [...lane(v, 0), ...lane(v, 1), op, ...lane(v, 2), op, ...lane(v, 3), op];
    return [...s('end', add(g('p'), g('n'))), ...s('i', g('p')), ...s('m', fsplat(cf(-1e30))),
      ...loop([...s('m', fmax(g('m'), ld(g('i')))), ...s('i', add(g('i'), ci(16)))], less(g('i'), g('end'))),
      ...s('m', fsplat(across(g('m'), 0x97))), ...s('i', g('p')),
      ...loop([...s('z', fmul(fmax(fsub(ld(g('i')), g('m')), fsplat(cf(-87))), fsplat(cf(1.44269504)))), ...s('q', S(0x6a, g('z'))), ...s('z', fsub(g('z'), g('q'))),
        ...s('z', fmul(poly.slice(1).reduce((a, c) => fadd(fmul(a, g('z')), c), poly[0]), [...S(0xae, S(0xf8, g('q')), isplat(ci(127))), ...ci(23), 0xfd, ...U(0xab)])),
        ...s('sum', fadd(g('sum'), g('z'))), ...st(g('i'), g('z')), ...s('i', add(g('i'), ci(16)))], less(g('i'), g('end'))),
      ...s('m', fsplat([...cf(1), ...across(g('sum'), 0x92), 0x95])), ...s('i', g('p')),
      ...loop([...st(g('i'), fmul(ld(g('i')), g('m'))), ...s('i', add(g('i'), ci(16)))], less(g('i'), g('end')))];
  });
  // שורה כפול קנה מידה -> מספרים שלמים של 16 סיביות. מחזיר את גודל הצעד
  fn('quant', 'x:i r:i n:i q:i', 'f', 'i:i o:i m:v k:v s:f', (g, s) => {
    const v = o => fmul(ld(add(g('x'), g('i')), o), ld(add(g('r'), g('i')), o)), whole = o => S(0xf8, S(0x6a, fmul(v(o), g('k'))));
    return [...loop([...s('m', fmax(g('m'), fmax(S(0xe0, v(0)), S(0xe0, v(16))))), ...s('i', add(g('i'), ci(32)))], less(g('i'), g('n'))),
      ...s('s', [...lane(g('m'), 0), ...lane(g('m'), 1), 0x97, ...lane(g('m'), 2), 0x97, ...lane(g('m'), 3), 0x97, ...cf(1e-30), 0x97]),
      ...s('k', fsplat([...cf(4095), ...g('s'), 0x95])), ...s('i', ci(0)),
      ...loop([...st(add(g('q'), g('o')), S(0x85, whole(0), whole(16))), ...s('o', add(g('o'), ci(16))), ...s('i', add(g('i'), ci(32)))], less(g('i'), g('n'))),
      ...g('s'), ...cf(4095), 0x95];
  });
  // קונבולוציה נפרדת לכל ערוץ, 16 ערוצים: y += סכום של x[i] * w[i]
  fn('deep', 'x:i xs:i w:i ws:i k:i y:i', '', R4.map(r => `a${r}:v`).join(' '), (g, s) => [
    ...R4.flatMap(r => s('a' + r, ld(g('y'), 16 * r))),
    ...loop([...R4.flatMap(r => s('a' + r, fadd(g('a' + r), fmul(ld(g('x'), 16 * r), ld(g('w'), 16 * r))))), ...s('x', add(g('x'), g('xs'))), ...s('w', add(g('w'), g('ws'))), ...s('k', add(g('k'), ci(-1)))], g('k')),
    ...R4.flatMap(r => st(g('y'), g('a' + r), 16 * r))]);
  // המרחק בין רגע לרגע: y += p0*e0 + p1*e1 + p2*e2 + p3*e3
  fn('rel', 'y:i n:i e:i es:i p:i', '', 'end:i e1:i e2:i e3:i ' + R4.map(r => `p${r}:v`).join(' '), (g, s) => {
    const E = ['e', 'e1', 'e2', 'e3'];
    return [...s('end', add(g('y'), g('n'))), ...s('e1', add(g('e'), g('es'))), ...s('e2', add(g('e1'), g('es'))), ...s('e3', add(g('e2'), g('es'))), ...R4.flatMap(r => s('p' + r, spl(g('p'), 4 * r))),
      ...loop([...st(g('y'), R4.reduce((a, r) => fadd(a, fmul(g('p' + r), ld(g(E[r])))), ld(g('y')))), ...E.flatMap(e => s(e, add(g(e), ci(16)))), ...s('y', add(g('y'), ci(16)))], less(g('y'), g('end')))];
  });
  const text = s => sized([...s].map(c => c.charCodeAt(0))), part = (id, body) => [id, ...sized(body)];
  const bytes = new Uint8Array([0, 0x61, 0x73, 0x6d, 1, 0, 0, 0, ...part(1, vec(fns.map(f => f.type))), ...part(2, [1, ...text('e'), ...text('m'), 2, 0, 1]), ...part(3, vec(fns.map((f, i) => U(i)))),
    ...part(7, vec(fns.map((f, i) => [...text(f.name), 0, ...U(i)]))), ...part(10, vec(fns.map(f => sized(f.code))))]);
  return new WebAssembly.Instance(new WebAssembly.Module(bytes), { e: { m: memory } }).exports;
}

// ---------- קריאת הקובץ ----------
async function inflate(b) {
  return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
}
function halves(u8) {
  const h = new Uint16Array(u8.buffer, u8.byteOffset, u8.byteLength >> 1), o = new Float32Array(h.length);
  for (let i = 0; i < h.length; i++) {
    const v = h[i], s = v & 0x8000 ? -1 : 1, e = (v >> 10) & 31, m = v & 1023;
    o[i] = s * (e === 0 ? m * 2 ** -24 : e === 31 ? (m ? NaN : Infinity) : (1 + m / 1024) * 2 ** (e - 15));
  }
  return o;
}
const AS_FLOAT = new Set(['h.emb', 'h.conv']), TURNED = new Set(['h.pw', 'h.ow']);          // המפענח קורא את שתי האחרונות על הצד

/** קובץ אחד -> כל המשקולות, ארוזות בזיכרון של WebAssembly. */
export async function load(file, tick = () => {}) {
  const u8 = new Uint8Array(file), dv = new DataView(u8.buffer, u8.byteOffset);
  if (String.fromCharCode(...u8.subarray(0, 4)) !== 'EAR2') throw new Error('קובץ התמלול פגום');
  const size = dv.getUint32(4, true), H = JSON.parse(new TextDecoder().decode(u8.subarray(8, 8 + size)));
  let at = 8 + size;
  const blob = H.blobs.map(n => { const b = u8.slice(at, at + n); at += n; return b; });
  if (at !== u8.length) throw new Error('קובץ התמלול לא שלם');
  const [ints, freq, far, small] = await Promise.all(blob.slice(0, 4).map(inflate));
  const q = new Int8Array(ints.buffer), rows = H.mats.reduce((a, m) => a + m[1], 0), cols = H.mats.reduce((a, m) => a + m[2], 0);
  const r = q.subarray(0, rows), c = q.subarray(rows, rows + cols), ca = q.subarray(rows + cols, 2 * rows + cols), cb = q.subarray(2 * rows + cols);
  const K = H.classes, NS = 2 * H.top + 1, bits = H.bits, M = 1 << bits, mask = M - 1, f = new Uint16Array(freq.buffer);
  const sym = new Int8Array(K * M), F = new Uint16Array(K * M), B = new Uint16Array(K * M);
  for (let k = 0, w = 0; k < K; k++) for (let s = 0; s < NS; s++) for (let j = 0, n = f[k * NS + s]; j < n; j++, w++) { sym[w] = s - H.top; F[w] = n; B[w] = j; }
  const x = new Uint32Array(blob[4].buffer), words = new Uint16Array(blob[5].buffer), L = H.lanes;
  const farAt = new Uint32Array(far.buffer, 0, H.far), farV = new Int16Array(far.buffer, 4 * H.far, H.far);
  const sorted = [...farAt.keys()].sort((a, b) => farAt[a] - farAt[b]);

  // כמה מקום צריך: המשקולות, ואחריהן שטח העבודה
  let need = 1024;
  for (const [name, h, w, , kind] of H.mats) need += kind === 2 ? 4 * h * w + 64 : AS_FLOAT.has(name) ? 0 : TURNED.has(name) ? up(h, 8) * w + 8 * (up(h, 8) + w) + 64 : h * w + 8 * (h + w) + 64;
  need += small.length * 2 + 65536;
  const memory = new WebAssembly.Memory({ initial: Math.ceil((need + 44e6) / 65536) });
  const i8 = new Int8Array(memory.buffer), f32 = new Float32Array(memory.buffer);
  let top = 1024;
  const take = n => { const p = top; top = up(top + n, 16); return p; };
  const W = {};
  let p = 0, lane = 0, pos = 0, nf = 0, i0 = 0, j0 = 0;
  for (const [name, h, w, d, kind] of H.mats) {
    const scale = (kind ? 1 : H.D) * 2 ** (d / 6), rs = Float32Array.from({ length: h }, (_, i) => 2 ** (-r[i0 + i] / 6)), cs = Float32Array.from({ length: w }, (_, j) => 2 ** (-c[j0 + j] / 6));
    const flat = kind === 2 || AS_FLOAT.has(name), turned = TURNED.has(name), I = turned ? w : h, O = turned ? h : w, O8 = up(O, 8);
    const at = flat ? (kind === 2 ? take(4 * h * w) : 0) : take(I * O8), out = flat && kind !== 2 ? new Float32Array(h * w) : null, extra = [];
    for (let i = 0; i < h; i++) {
      const cr = ca[i0 + i] + H.zero, k0 = rs[i] * scale;
      for (let j = 0; j < w; j++, p++) {
        let k = cr + cb[j0 + j];
        k = k < 0 ? 0 : k >= K ? K - 1 : k;
        const s = x[lane], t = (k << bits) + (s & mask);
        let v = sym[t], n = (Math.imul(F[t], s >>> bits) + B[t]) >>> 0;
        if (n < 65536) n = ((n << 16) | words[pos++]) >>> 0;
        x[lane] = n;
        if (++lane === L) lane = 0;
        if (nf < sorted.length && farAt[sorted[nf]] === p) {
          v = farV[sorted[nf++]];
          if (!flat) { const near = Math.max(-127, Math.min(127, v)); extra.push([turned ? j : i, turned ? i : j, v - near]); v = near; }
        }
        if (kind === 2) f32[(at >> 2) + j * h + i] = v * k0 * cs[j];                    // [מקום בגרעין, ערוץ]
        else if (flat) out[i * w + j] = v * k0 * cs[j];
        else if (turned) i8[at + (i >> 3) * I * 8 + (j >> 1) * 16 + (i & 7) * 2 + (j & 1)] = v;
        else i8[at + (j >> 3) * I * 8 + (i >> 1) * 16 + (j & 7) * 2 + (i & 1)] = v;
      }
    }
    if (kind === 2) W[name] = { p: at, d: h, k: w };
    else if (flat) W[name + '.w'] = out;
    else {
      const ip = take(4 * I), op = take(4 * O8);
      f32.set(turned ? cs : rs, ip >> 2);
      for (let o = 0; o < O; o++) f32[(op >> 2) + o] = (turned ? rs : cs)[o] * scale;
      W[name + '.w'] = { p: at, I, O, O8, r: ip, c: op, extra };
    }
    i0 += h; j0 += w;
    tick(p / H.n);
  }
  const v = halves(small);
  let a = 0;
  for (const [name, shape] of H.small) { const n = shape.reduce((x, y) => x * y, 1); W[name] = v.slice(a, a + n); W[name].shape = shape; a += n; }
  const zero = take(4 * 2048);
  for (const name in W) if (name.endsWith('.w') && W[name].p) {                            // התוספת הקבועה יושבת ליד המטריצה
    const b = W[name.slice(0, -2) + '.b'] || (name === 'h.pw.w' ? W['h.pb'] : name === 'h.ow.w' ? W['h.ob'] : null);
    W[name].b = b ? take(4 * W[name].O8) : zero;
    if (b) f32.set(b, W[name].b >> 2);
  }
  return new Net(W, H.vocab, memory, top);
}

// ---------- הקול כתמונה של תדרים (כמו kaldi) ----------
let bank = null;
function banks() {
  const n = 80, nfft = 512, mel = f => 1127 * Math.log(1 + f / 700), lo = mel(20), d = (mel(SR / 2 - 400) - lo) / (n + 1), rows = [];
  for (let k = 0; k < n; k++) {
    const w = [];
    let from = -1;
    for (let b = 0; b < nfft / 2; b++) { const m = (mel(SR / nfft * b) - lo) / d, v = Math.min(m - k, k + 2 - m); if (v > 0) { if (from < 0) from = b; w.push(v); } }
    rows.push([from, Float32Array.from(w)]);
  }
  const win = Float32Array.from({ length: 400 }, (_, i) => (0.5 - 0.5 * Math.cos(2 * Math.PI * i / 399)) ** 0.85);
  const cos = Float64Array.from({ length: 256 }, (_, i) => Math.cos(2 * Math.PI * i / 512)), sin = Float64Array.from({ length: 256 }, (_, i) => -Math.sin(2 * Math.PI * i / 512));
  const rev = Uint16Array.from({ length: 512 }, (_, i) => { let r = 0; for (let b = 0; b < 9; b++) r |= ((i >> b) & 1) << (8 - b); return r; });
  return { rows, win, cos, sin, rev };
}
export function fbank(x) {
  const { rows, win, cos, sin, rev } = bank ||= banks(), L = x.length, n = Math.floor((L + 80) / 160), out = new Float32Array(n * 80);
  const f = new Float64Array(400), re = new Float64Array(512), im = new Float64Array(512), pw = new Float64Array(257);
  for (let t = 0; t < n; t++) {
    let mean = 0;
    for (let i = 0; i < 400; i++) { let k = 160 * t + 80 - 200 + i; if (k < 0) k = -k - 1; if (k >= L) k = 2 * L - 1 - k; f[i] = x[Math.max(0, Math.min(L - 1, k))]; mean += f[i]; }
    mean /= 400;
    re.fill(0); im.fill(0);
    for (let i = 0; i < 400; i++) re[rev[i]] = (i ? f[i] - mean - 0.97 * (f[i - 1] - mean) : (f[0] - mean) * 0.03) * win[i];
    for (let s = 1; s < 512; s <<= 1) for (let k = 0, g = 256 / s; k < s; k++) {
      const c = cos[k * g], w = sin[k * g];
      for (let a = k; a < 512; a += 2 * s) { const b = a + s, u = re[b] * c - im[b] * w, v = re[b] * w + im[b] * c; re[b] = re[a] - u; im[b] = im[a] - v; re[a] += u; im[a] += v; }
    }
    for (let k = 0; k <= 256; k++) pw[k] = re[k] * re[k] + im[k] * im[k];
    for (let b = 0; b < 80; b++) { const [from, w] = rows[b]; let s = 0; for (let i = 0; i < w.length; i++) s += w[i] * pw[from + i]; out[t * 80 + b] = Math.log(Math.max(s, 1.1920929e-7)); }
  }
  return out;
}

// ---------- הרשת ----------
const FINE = 128, EDGE = 18;                    // log(1+e^z) ו-sigmoid מתוך טבלה, עם קירוב ישר בין הנקודות
const PLUS = Float32Array.from({ length: 2 * EDGE * FINE + 2 }, (_, i) => Math.log1p(Math.exp(i / FINE - EDGE)));
const SIG = Float32Array.from({ length: 2 * EDGE * FINE + 2 }, (_, i) => 1 / (1 + Math.exp(EDGE - i / FINE)));

class Net {
  constructor(W, vocab, memory, base) {
    Object.assign(this, { W, vocab, memory, base, top: base, k: kernels(memory) });
    this.see();
    this.q = this.take(64 * 2432 * 2); this.rs = this.take(4 * 64);
    this.base = this.top;
    this.pe = new Map();
  }
  see() { this.f = new Float32Array(this.memory.buffer); }
  take(n) {
    const p = this.top;
    this.top = up(p + n, 16);
    const over = this.top - this.memory.buffer.byteLength;
    if (over > 0) { this.memory.grow(Math.ceil(over / 65536) + 64); this.see(); }
    return p;
  }
  mat(n, d) { return { p: this.take(4 * up(n, 4) * d), n, d }; }
  row(X, t) { const a = (X.p >> 2) + t * X.d; return this.f.subarray(a, a + X.d); }

  /** X · W + b */
  lin(name, X) {
    const m = this.W[name + '.w'], { I, O8 } = m, Y = this.mat(X.n, O8), k = this.k, xs = 2 * I, ys = 4 * O8, rows = up(X.n, 4);
    this.f.fill(0, (X.p >> 2) + X.n * X.d, (X.p >> 2) + rows * X.d);
    for (let a = 0; a < rows; a += 64) {
      const n = Math.min(64, rows - a);
      for (let t = 0; t < n; t++) this.f[(this.rs >> 2) + t] = k.quant(X.p + 4 * (a + t) * X.d, m.r, 4 * I, this.q + t * xs);
      for (let o = 0; o < O8; o += 8) { const w = m.p + o * I; for (let t = 0; t < n; t += 4) k.dot(this.q + t * xs, xs, w, w + 8 * I, Y.p + (a + t) * ys + 4 * o, ys, this.rs + 4 * t, m.c + 4 * o, m.b + 4 * o); }
    }
    for (const [i, o, v] of m.extra) { const g = v * this.f[(m.r >> 2) + i] * this.f[(m.c >> 2) + o]; for (let t = 0; t < X.n; t++) this.f[(Y.p >> 2) + t * O8 + o] += g * this.f[(X.p >> 2) + t * X.d + i]; }
    return Y;
  }
  /** log(1 + exp(x - shift)) - 0.08 x - minus, במקום */
  act(X, shift, minus) {
    const f = this.f;
    for (let i = X.p >> 2, e = i + X.n * X.d; i < e; i++) {
      const x = f[i], z = (x - shift + EDGE) * FINE;
      let y;
      if (z <= 0) y = 0;
      else if (z >= 2 * EDGE * FINE) y = x - shift;
      else { const k = z | 0; y = PLUS[k] + (z - k) * (PLUS[k + 1] - PLUS[k]); }
      f[i] = y - 0.08 * x - minus;
    }
    return X;
  }
  swl(X) { return this.act(X, 4, 0.035); }
  swr(X) { return this.act(X, 1, 0.313261687); }
  add(X, Y) { const f = this.f; for (let i = X.p >> 2, j = Y.p >> 2, e = i + X.n * X.d; i < e; i++, j++) f[i] += f[j]; return X; }
  norm(name, X) {
    const b = this.W[name + '.bias'], g = Math.exp(this.W[name + '.scale'][0]), f = this.f;
    for (let t = 0; t < X.n; t++) {
      const a = (X.p >> 2) + t * X.d;
      let s = 0;
      for (let i = 0; i < X.d; i++) { const v = f[a + i] - b[i]; s += v * v; }
      s = g / Math.sqrt(s / X.d);
      for (let i = 0; i < X.d; i++) f[a + i] *= s;
    }
    return X;
  }
  /** [זמן, תדר, ערוץ] · גרעין של 3x3 */
  conv(X, F, C, name, st, sf) {
    const w = this.W[name + '.w'], b = this.W[name + '.b'], [N, , ,] = w.shape, n = 9 * C, T = Math.floor((X.n - 3) / st) + 1, G = Math.floor((F - 3) / sf) + 1, N8 = up(N, 8), Y = this.mat(T, G * N8), keep = this.top;
    const pack = this.take(4 * n * N8), a = this.take(4 * 4 * n), y = this.take(4 * 4 * N8);
    let f = this.f;
    for (let o = 0; o < N; o++) for (let c = 0; c < C; c++) for (let i = 0; i < 9; i++) f[(pack >> 2) + (o >> 3) * n * 8 + (i * C + c) * 8 + (o & 7)] = w[(o * C + c) * 9 + i];
    const total = T * G, x = X.p >> 2, rowF = F * C;
    for (let g = 0; g < total; g += 4) {
      for (let r = 0; r < 4 && g + r < total; r++) { const t = ((g + r) / G | 0) * st, q = ((g + r) % G) * sf; for (let i = 0; i < 3; i++) { const s = x + (t + i) * rowF + q * C; f.copyWithin((a >> 2) + r * n + 3 * C * i, s, s + 3 * C); } }
      for (let o = 0; o < N8; o += 8) this.k.gem(a, 4 * n, pack + 4 * n * o, pack + 4 * n * (o + 8), y + 4 * o, 4 * N8);
      for (let r = 0; r < 4 && g + r < total; r++) { const d = (Y.p >> 2) + (g + r) * N8; for (let o = 0; o < N; o++) f[d + o] = f[(y >> 2) + r * N8 + o] + b[o]; }
    }
    this.top = keep;
    return [Y, G, N8];
  }
  /** [פריימים של 10ms, 80] -> [פריימים של 20ms, 192] */
  front(m) {
    const n = m.length / 80, X = this.mat(n, 82), f = this.f;
    for (let t = 0; t < n; t++) { const a = (X.p >> 2) + t * 82; f[a] = f[a + 81] = 0; f.set(m.subarray(t * 80, t * 80 + 80), a + 1); }
    let [Y, F, C] = this.conv(X, 82, 1, 'e.c0', 1, 1);
    [Y, F, C] = this.conv(this.swr(Y), F, C, 'e.c4', 2, 2);
    [Y, F, C] = this.conv(this.swr(Y), F, C, 'e.c7', 1, 2);
    this.swr(Y);
    const T = Y.n, G = F + 6, P = this.mat(T + 6, G * C), D = this.mat(T * F, C), w = this.W['e.dw.w'], b = this.W['e.dw.b'], kw = this.take(4 * 49 * C);
    this.f.fill(0, P.p >> 2, (P.p >> 2) + (T + 6) * G * C);
    for (let t = 0; t < T; t++) this.f.set(this.row(Y, t), (P.p >> 2) + ((t + 3) * G + 3) * C);
    for (let c = 0; c < C; c++) for (let i = 0; i < 49; i++) this.f[(kw >> 2) + i * C + c] = w[c * 49 + i];
    for (let t = 0; t < T; t++) for (let q = 0; q < F; q++) {
      const y = D.p + 4 * (t * F + q) * C;
      this.f.set(b, y >> 2);
      for (let i = 0; i < 7; i++) for (let c = 0; c < C; c += 16) this.k.deep(P.p + 4 * (((t + i) * G + q) * C + c), 4 * C, kw + 4 * (i * 7 * C + c), 4 * C, 7, y + 4 * c);
    }
    const Z = this.lin('e.pw2', this.swl(this.lin('e.pw1', D)));
    this.add({ p: Y.p, n: T, d: F * C }, Z);
    // הרשת מצפה לסדר [ערוץ, תדר]
    const V = this.mat(T, F * C);
    for (let t = 0; t < T; t++) { const s = (Y.p >> 2) + t * F * C, d = (V.p >> 2) + t * F * C; for (let c = 0; c < C; c++) for (let q = 0; q < F; q++) this.f[d + c * F + q] = this.f[s + q * C + c]; }
    return this.norm('e.norm', this.lin('e.out', V));
  }
  positions(T) {
    let P = this.pe.get(T);
    if (!P) {
      const n = 2 * T - 1, c = Math.sqrt(POS);
      P = new Float32Array(n * POS);
      for (let i = 0; i < n; i++) {
        const x = i - (T - 1), y = Math.atan(c * Math.sign(x) * (Math.log(Math.abs(x) + c) - Math.log(c)) / (POS / (2 * Math.PI)));
        for (let k = 0; k < POS / 2; k++) { P[i * POS + 2 * k] = Math.cos(y * (1 + k)); P[i * POS + 2 * k + 1] = Math.sin(y * (1 + k)); }
        P[i * POS + POS - 1] = 1;
      }
      this.pe.set(T, P);
    }
    const X = this.mat(2 * T - 1, POS);
    this.f.set(P, X.p >> 2);
    return X;
  }
  attention(n, X, H, pe) {
    const T = X.n, T8 = up(T, 8), A = this.mat(H * up(T, 4), T8), keep = this.top, Q = this.lin(n + '.att', X), E = this.lin(n + '.pos', pe), len = 2 * T - 1, L4 = up(len, 4);
    const pack = this.take(4 * QD * T8), rel = this.take(4 * PD * L4), f = this.f, k = this.k, d = Q.d, rows = up(T, 4);
    f.fill(0, (Q.p >> 2) + T * d, (Q.p >> 2) + rows * d);
    for (let h = 0; h < H; h++) {
      const S = A.p + 4 * h * rows * T8, kk = (Q.p >> 2) + H * QD + h * QD;
      for (let u = 0; u < T8; u++) { const b = (pack >> 2) + (u >> 3) * QD * 8 + (u & 7); for (let i = 0; i < QD; i++) f[b + 8 * i] = u < T ? f[kk + u * d + i] : 0; }
      for (let t = 0; t < rows; t += 4) for (let u = 0; u < T8; u += 8) k.gem(Q.p + 4 * (t * d + h * QD), 4 * d, pack + 4 * QD * u, pack + 4 * QD * (u + 8), S + 4 * (t * T8 + u), 4 * T8);
      for (let i = 0; i < len; i++) for (let j = 0; j < PD; j++) f[(rel >> 2) + j * L4 + i] = f[(E.p >> 2) + i * E.d + h * PD + j];
      for (let t = 0; t < T; t++) {                                  // המרחק בין כל שני רגעים
        const y = S + 4 * t * T8, whole = T & ~3, p = (Q.p >> 2) + t * d + 2 * H * QD + h * PD, o = T - 1 - t;
        if (whole) k.rel(y, 4 * whole, rel + 4 * o, 4 * L4, 4 * p);
        for (let u = whole; u < T; u++) { let s = 0; for (let j = 0; j < PD; j++) s += f[p + j] * f[(rel >> 2) + j * L4 + o + u]; f[(y >> 2) + u] += s; }
        for (let u = T; u < T8; u++) f[(y >> 2) + u] = -1e9;
        k.soft(y, 4 * T8);
      }
    }
    this.top = keep;
    return { ...A, H, T, T8, rows };
  }
  /** [ראשים, זמן, זמן] על [זמן, ראשים * d] */
  mix(A, X, H) {
    const { T, T8, rows } = A, d = X.d / H, d8 = up(d, 8), Y = this.mat(T, X.d), keep = this.top, pack = this.take(4 * T * 8), y = this.take(4 * rows * 8), f = this.f;
    for (let h = 0; h < H; h++) for (let c = 0; c < d8; c += 8) {
      const n = Math.min(8, d - c), s = (X.p >> 2) + h * d + c, o = (Y.p >> 2) + h * d + c;
      for (let t = 0; t < T; t++) for (let i = 0; i < 8; i++) f[(pack >> 2) + 8 * t + i] = i < n ? f[s + t * X.d + i] : 0;
      for (let t = 0; t < rows; t += 4) this.k.gem(A.p + 4 * (h * rows + t) * T8, 4 * T8, pack, pack + 32 * T, y + 32 * t, 32);
      for (let t = 0; t < T; t++) for (let i = 0; i < n; i++) f[o + t * X.d + i] = f[(y >> 2) + 8 * t + i];
    }
    this.top = keep;
    return Y;
  }
  glu(n, X, K) {
    const W = this.W, V = this.lin(n + '.in', X), T = X.n, D = V.d / 2, h = K >> 1, P = this.mat(T + 2 * h, D), f = this.f, Z = this.mat(T, D), U = this.mat(T, D);
    f.fill(0, P.p >> 2, (P.p >> 2) + (T + 2 * h) * D);
    for (let t = 0; t < T; t++) {
      const v = (V.p >> 2) + t * 2 * D, o = (P.p >> 2) + (t + h) * D;
      for (let i = 0; i < D; i++) { const z = (f[v + D + i] + EDGE) * FINE; let g; if (z <= 0) g = 0; else if (z >= 2 * EDGE * FINE) g = 1; else { const k = z | 0; g = SIG[k] + (z - k) * (SIG[k + 1] - SIG[k]); } f[o + i] = f[v + i] * g; }
    }
    const cw = W[n + '.cw'], kw = W[n + '.kw'], cb = W[n + '.cb'], kb = W[n + '.kb'], L = W[n + '.L'], R = W[n + '.R'], m = Math.min(T, L.k);
    for (let t = 0; t < T; t++) {
      f.set(cb, (Z.p >> 2) + t * D); f.set(kb, (U.p >> 2) + t * D);
      for (let c = 0; c < D; c += 16) {
        this.k.deep(P.p + 4 * (t * D + c), 4 * D, cw.p + 4 * c, 4 * D, cw.k, Z.p + 4 * (t * D + c));
        this.k.deep(P.p + 4 * (t * D + c), 4 * D, kw.p + 4 * c, 4 * D, kw.k, U.p + 4 * (t * D + c));
      }
      const z = (Z.p >> 2) + t * D, u = (U.p >> 2) + t * D, l = t < m ? (L.p >> 2) + t * D : -1, r = t >= T - m ? (R.p >> 2) + (R.k - m + t - (T - m)) * D : -1;
      for (let i = 0; i < D; i++) f[z + i] += f[u + i] * (1 + (l < 0 ? 0 : f[l + i]) + (r < 0 ? 0 : f[r + i]));
    }
    return this.lin(n + '.out', this.swr(Z));
  }
  layer(n, x, H, K, pe) {
    const W = this.W, T = x.n, D = x.d, X = this.mat(T, D), keep = this.top;
    let f = this.f;
    f.copyWithin(X.p >> 2, x.p >> 2, (x.p >> 2) + T * D);
    const A = this.attention(n, x, H, pe), base = this.top;
    const plus = Y => { this.add(X, Y); this.top = base; }, ff = k => plus(this.lin(`${n}.f${k}.out`, this.swl(this.lin(`${n}.f${k}.in`, X))));
    ff(1);
    {
      const Q = this.lin(n + '.na.in', X), d = Q.d / 3, V = this.mat(T, d);
      f = this.f;
      for (let t = 0; t < T; t++) { const q = (Q.p >> 2) + t * Q.d, v = (V.p >> 2) + t * d; for (let i = 0; i < d; i++) f[v + i] = f[q + d + i] * Math.tanh(f[q + i]); }
      const M = this.mix(A, V, 1);
      f = this.f;
      for (let t = 0; t < T; t++) { const q = (Q.p >> 2) + t * Q.d + 2 * d, v = (M.p >> 2) + t * d; for (let i = 0; i < d; i++) f[v + i] *= f[q + i]; }
      plus(this.lin(n + '.na.out', M));
    }
    plus(this.lin(n + '.s1.out', this.mix(A, this.lin(n + '.s1.in', X), H)));
    plus(this.glu(n + '.c1', X, K));
    ff(2);
    const blend = w => { f = this.f; for (let t = 0; t < T; t++) { const a = (x.p >> 2) + t * D, b = (X.p >> 2) + t * D; for (let i = 0; i < D; i++) f[b + i] = f[a + i] + (f[b + i] - f[a + i]) * w[i]; } };
    blend(W[n + '.mid']);
    plus(this.lin(n + '.s2.out', this.mix(A, this.lin(n + '.s2.in', X), H)));
    plus(this.glu(n + '.c2', X, K));
    ff(3);
    this.norm(n + '.norm', X);
    blend(W[n + '.by']);
    this.top = keep;
    return X;
  }
  shrink(X, w) {
    const d = w.length, n = Math.ceil(X.n / d), Y = this.mat(n, X.d), f = this.f;
    f.fill(0, Y.p >> 2, (Y.p >> 2) + n * X.d);
    for (let t = 0; t < n; t++) for (let k = 0; k < d; k++) { const s = (X.p >> 2) + Math.min(X.n - 1, t * d + k) * X.d, o = (Y.p >> 2) + t * X.d; for (let i = 0; i < X.d; i++) f[o + i] += f[s + i] * w[k]; }
    return Y;
  }
  /** [פריימים של 10ms, 80] -> [פריימים של 40ms, 512] */
  run(m) {
    this.top = this.base;
    let x = this.front(m), T = x.n;
    {                                                                 // שטח העבודה של החלק הראשון מתפנה
      const c = this.f.slice(x.p >> 2, (x.p >> 2) + T * x.d);
      this.top = this.base;
      x = { ...this.mat(T, x.d) };
      this.f.set(c, x.p >> 2);
    }
    const outs = [];
    DIMS.forEach((D, i) => {
      const d = DOWN[i], X = this.mat(T, D), copy = Math.min(D, x.d);
      for (let t = 0; t < T; t++) { const a = (X.p >> 2) + t * D, b = (x.p >> 2) + t * x.d; this.f.copyWithin(a, b, b + copy); this.f.fill(0, a + copy, a + D); }
      const keep = this.top;
      let y = d > 1 ? this.shrink(X, this.W[i + '.down']) : X;
      const pe = this.positions(y.n);
      for (let j = 0; j < LAYERS[i]; j++) y = this.layer(`${i}.${j}`, y, HEADS[i], KERN[i], pe);
      const w = this.W[i + '.comb'], f = this.f;
      for (let t = 0; t < T; t++) { const a = (X.p >> 2) + t * D, b = (y.p >> 2) + (t / d | 0) * D; for (let k = 0; k < D; k++) f[a + k] = d > 1 ? f[a + k] + (f[b + k] - f[a + k]) * w[k] : f[b + k]; }
      this.top = keep;
      outs.push(x = X);
    });
    const Y = this.mat(T, 512);
    let cur = 0;
    for (const i of [5, 4, 3]) { for (let t = 0; t < T; t++) { const b = (outs[i].p >> 2) + t * DIMS[i]; this.f.copyWithin((Y.p >> 2) + t * 512 + cur, b + cur, b + DIMS[i]); } cur = DIMS[i]; }
    const E = this.lin('proj', this.shrink(Y, this.W.down)), out = [];
    for (let t = 0; t < E.n; t++) out.push(this.row(E, t).slice());
    this.top = this.base;
    return out;
  }
}

/** הקול של קטע (16kHz) -> מה שהרשת שמעה בכל 40 מילישניות */
export function sound(net, x) {
  const a = Math.trunc(HEAD * SR), y = new Float32Array(a + x.length + Math.trunc(TAIL * SR));
  y.set(x, a);
  return net.run(fbank(y));
}

// ---------- מהרשת למילים ----------
const RATED = { NOT_A_WORD: 3, RARE: 0.15 };
const lae = (a, b) => a > b ? a + Math.log1p(Math.exp(b - a)) : b === -Infinity ? a : b + Math.log1p(Math.exp(a - b));

/** המפענח: בכל רגע, מה הסימן הבא לפי הקול ולפי שני הסימנים האחרונים. */
export class Heads {
  constructor(net) {
    this.net = net; this.tok = net.vocab; this.n = this.tok.length;
    this.emb = net.W['h.emb.w']; this.conv = net.W['h.conv.w'];
    this.start = this.tok.map(t => t.startsWith('▁'));
    this.text = this.tok.map((t, i) => i > 2 ? t.replace(/^▁+|▁+$/g, '') : '');
    this.free = this.tok.map((t, i) => i > 2 && /^[,.?!:;…\-–—]+$/.test(t) ? i : -1).filter(i => i >= 0);          // פיסוק: לא משנה מה נאמר
    this.first = new Map();
    this.tok.forEach((t, i) => { if (i > 2) { const c = t.slice(0, 1); if (!this.first.has(c)) this.first.set(c, []); this.first.get(c).push(i); } });
    this.memo = new Map();
  }
  dec(a, b) {
    const key = a * 1000 + b;
    let r = this.memo.get(key);
    if (!r) {
      const net = this.net, keep = net.top, X = net.mat(1, 512), f = net.f, o = X.p >> 2;
      for (let g = 0; g < 128; g++) for (let k = 0; k < 4; k++) {
        let s = 0;
        for (let c = 0; c < 4; c++) { const w = (g * 4 + k) * 8 + c * 2; if (a >= 0) s += this.emb[a * 512 + g * 4 + c] * this.conv[w]; s += this.emb[b * 512 + g * 4 + c] * this.conv[w + 1]; }
        f[o + g * 4 + k] = s > 0 ? s : 0;
      }
      r = net.row(net.lin('h.pw', X), 0).slice();
      net.top = keep;
      this.memo.set(key, r);
    }
    return r;
  }
  /** לכל מסלול: ההסתברות של כל סימן ברגע הזה */
  probs(enc, ctxs) {
    const net = this.net, keep = net.top, D = ctxs.map(([a, b]) => this.dec(a, b)), X = net.mat(ctxs.length, 512);
    D.forEach((d, k) => { const f = net.f, o = (X.p >> 2) + k * 512; for (let i = 0; i < 512; i++) f[o + i] = Math.tanh(enc[i] + d[i]); });
    const Y = net.lin('h.ow', X), out = [];
    for (let k = 0; k < ctxs.length; k++) { const a = (Y.p >> 2) + k * Y.d; net.f.fill(-1e9, a + this.n, a + Y.d); net.k.soft(4 * a, 4 * Y.d); out.push(net.f.slice(a, a + this.n)); }
    net.top = keep;
    return out;
  }
}

/** חיפוש בכמה מסלולים. מחזיר [הסימנים של המסלול הטוב [[סימן, פריים]], חלופות [[מילה, פריים ראשון, פריים אחרון, פער]]] */
export function search(H, E, width = 8) {
  const root = { kids: new Map() }, step = (n, y) => { let k = n.kids.get(y); if (!k) n.kids.set(y, k = { kids: new Map() }); return k; };
  let hyps = [{ s: 0, a: -1, b: 0, node: root, seq: null, w: '', at: 0, last: null }];
  const other = new Map(), note = (w, gap) => { const k = w.join('|'), o = other.get(k); if (!o || gap < o[3]) other.set(k, [...w, gap]); };
  for (let t = 0; t < E.length; t++) {
    const P = H.probs(E[t], hyps.map(h => [h.a, h.b])), made = new Map();
    hyps.forEach((h, i) => {
      const p = P[i], top = [];
      for (let y = 0; y < p.length; y++) if (p[y] >= 3.3546e-4 && (top.length < 5 || p[y] > p[top[4]])) { let k = top.length < 5 ? top.length : 4; top[k] = y; while (k && p[top[k]] > p[top[k - 1]]) { [top[k], top[k - 1]] = [top[k - 1], top[k]]; k--; } }
      for (const y of top) {
        const lp = Math.log(p[y]);
        let c;
        if (y === 0 || y === 2) c = { ...h, s: h.s + lp };
        else if (H.start[y] || !h.seq) c = { s: h.s + lp + (h.w ? rate(h.w) : 0), a: h.b, b: y, node: step(h.node, y), seq: { prev: h.seq, y, t }, w: H.text[y], at: t, last: h.w ? [h.w, h.at, h.seq.t] : h.last };
        else c = { s: h.s + lp, a: h.b, b: y, node: step(h.node, y), seq: { prev: h.seq, y, t }, w: h.w + H.text[y], at: h.at, last: h.last };
        const o = made.get(c.node);
        if (!o) made.set(c.node, c); else { const best = o.s >= c.s ? o : c; made.set(c.node, { ...best, s: lae(o.s, c.s) }); }
      }
    });
    hyps = [...made.values()].sort((x, y) => y.s - x.s).slice(0, width);
    const best = hyps[0].s;
    hyps = hyps.filter(h => h.s > best - 12);
    for (const h of hyps) if (h.last) note(h.last, best - h.s);
  }
  const full = h => h.s + (h.w ? rate(h.w) : 0), end = hyps.reduce((a, b) => full(b) > full(a) ? b : a);
  for (const h of hyps) if (h.w) note([h.w, h.at, h.seq.t], Math.max(0, end.s - h.s));
  const seq = [];
  for (let q = end.seq; q; q = q.prev) seq.push([q.y, q.t]);
  return [seq.reverse(), [...other.values()]];
}

/** [[המילה, פריים ראשון, פריים אחרון, סימן ראשון, סימן אחרון]]. פיסוק שיצא לבדו שייך למילה שלפניו. */
export function wordsOf(H, seq) {
  const out = [];
  seq.forEach(([y, t], i) => {
    const lone = !norm(H.text[y]) && !(i + 1 < seq.length && !H.start[seq[i + 1][0]]);
    if (out.length && (!H.start[y] || lone)) { const w = out[out.length - 1]; w[0] += H.text[y]; w[4] = i; if (norm(H.text[y])) w[2] = t; }
    else out.push([H.text[y], t, t, i, i]);
  });
  return out.filter(w => norm(w[0]));
}

/** מה עוד נשמע באותו מקום ממש: [[פער, מילה]], הקרובה קודם. */
export function options(words, k, other, most = 3) {
  const [, a, b] = words[k], skip = new Set(words.slice(Math.max(0, k - 3), k + 4).map(w => norm(w[0]))), out = new Map();
  for (const [v, x, y, g] of other) {
    const n = norm(v), o = out.get(n);
    if (n && !skip.has(n) && (Math.abs(x - a) <= 4 && Math.abs(y - b) <= 8 || Math.abs(y - b) <= 3 && Math.abs(x - a) <= 8) && g < (o ? o[0] : 99)) out.set(n, [g, v]);
  }
  return [...out.values()].sort((p, q) => p[0] - q[0]).slice(0, most);
}

/** הנוסח כפי שהוא נשמע: בלי פיסוק. */
export const spoken = t => t.replace(/״/g, '"').replace(/׳/g, "'").replace(/[^\p{L}\p{N}_'"]+/gu, ' ').split(/\s+/).filter(w => w && norm(w)).join(' ');

/** כמה מתאים לקול שלא נאמר בו כלום. */
export function silence(H, E, ctx = [-1, 0]) {
  return E.reduce((s, e) => { const p = H.probs(e, [ctx])[0]; return s + Math.log(Math.max(1e-38, p[0] + p[2])); }, 0);
}

/** כמה הנוסח הזה מתאים לקול (לוג הסתברות). כל חלוקה של הנוסח לסימנים נחשבת, והפיסוק חופשי. seen = זיכרון משותף לאותו קטע קול. */
export function fits(H, E, text, ctx = [-1, 0], seen = new Map(), width = 20) {
  const want = spoken(text).split(' ').filter(Boolean).map(w => '▁' + w).join('');
  if (!want) return -1e3;
  let hyps = [{ a: ctx[0], b: ctx[1], at: 0, s: 0 }];
  const LO = Math.exp(-14), LF = Math.exp(-9);
  for (let t = 0; t < E.length; t++) {
    const miss = [...new Map(hyps.filter(h => !seen.has(t + '|' + h.a + '|' + h.b)).map(h => [h.a + '|' + h.b, [h.a, h.b]])).values()];
    if (miss.length) H.probs(E[t], miss).forEach((p, i) => seen.set(t + '|' + miss[i][0] + '|' + miss[i][1], p));
    const made = new Map(), put = (a, b, at, s) => { const k = a + '|' + b + '|' + at, o = made.get(k); if (o) o.s = lae(o.s, s); else made.set(k, { a, b, at, s }); };
    for (const h of hyps) {
      const p = seen.get(t + '|' + h.a + '|' + h.b), c = want[h.at];
      put(h.a, h.b, h.at, h.s + Math.log(Math.max(1e-38, p[0] + p[2])));
      for (const go of c === '"' ? [h.at, h.at + 1] : [h.at])                  // גרשיים ("חז"ל"): לא תמיד נכתבים
        for (const y of H.first.get(want[go]) || []) if (p[y] > LO && want.startsWith(H.tok[y], go)) put(h.b, y, go + H.tok[y].length, h.s + Math.log(p[y]));
      if (h.at === want.length || c === '▁') for (const y of H.free) if (p[y] > LF) put(h.b, y, h.at, h.s + Math.log(p[y]));
    }
    const order = [...made.values()].sort((x, y) => y.s - x.s), top = order[0].s, count = new Map();
    hyps = [];
    for (const h of order) { const n = count.get(h.at) || 0; if (h.s > top - 25 && n < 2 && hyps.length < width) { hyps.push(h); count.set(h.at, n + 1); } }
  }
  const done = hyps.filter(h => h.at === want.length).map(h => h.s);
  return done.length ? done.reduce(lae) : -1e3;
}
export { RATED };
