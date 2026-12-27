// The engine's worker: Python (Pyodide) runs source/engine as it is, and ffmpeg stands behind its subprocess calls.
// The same file also serves as the transcriber: another worker, with fewer modules and the network of ear.js, that is ended when it is done.
// A message is {id, do, args}; the answer is {id, ok} or {id, error}. While it works it also sends {tell, value}.
import { loadPyodide } from '../lib/pyodide/pyodide.mjs';
import { connect } from './connect.js';
import { Disk } from './disk.js';

const HERE = new URL('../', import.meta.url).href;
// The modules of source/engine that work in a browser. Not here: the server's launcher, the big transcriber and the grammar model
const MODULES = ['audio', 'brand', 'builder', 'captions', 'common', 'compose', 'cover', 'cuts', 'drive', 'ear', 'edits', 'engine', 'faces_np', 'hear', 'hebrew', 'knowledge',
  'learn', 'lexicon', 'media', 'moments', 'music', 'net', 'notes', 'paint', 'people', 'pictures', 'project', 'scenes', 'server', 'services', 'speech', 'stage', 'texts', 'w_ear', 'w_faces'];
const ENGINE = [...MODULES.map(m => m + '.py'), 'lite/cv2.py', ...['__init__', 'dates', 'gematria', 'hebrewcal', 'parshios', 'utils'].map(m => `lite/pyluach/${m}.py`), 'web/stage.css', 'web/stage.js'];
const ASSETS = ['fonts/Rubik.ttf', 'fonts/Heebo.ttf', 'logos/nogea.png', 'logos/chabad.png', 'logos/nogea.mp4', 'vocab.txt.gz', 'mtcnn.npz'];
const LISTEN = ['brand', 'captions', 'common', 'cuts', 'ear', 'hear', 'hebrew', 'knowledge', 'learn', 'lexicon', 'media', 'moments', 'people', 'scenes', 'speech', 'texts', 'w_ear'].map(m => m + '.py');
const HOME = '/nogea/source', FOLDERS = { NOGEA_DATA: '/data', NOGEA_SHARED: '/data', NOGEA_RAW: '/raw', NOGEA_OUT: '/out', NOGEA_MUSIC: '/tunes' };

let py = null, core = null, site = null, disk = null;
const tell = (what, value) => postMessage({ tell: what, value });

// The big files that almost never change are kept on this device after the first visit. LIB: made of what is in them, so a change gives another name (tests/static.mjs says which)
const LIB = 'nogea-a8b7a87c', KEEP = /\/(lib|source\/assets)\/[^?]+$/, web = self.fetch.bind(self);
let got = 0, cut;                                            // bytes that arrived, for the progress bar. cut(): the network was lost, and whoever waits for a file would wait for ever
const lost = new Promise((_, no) => { cut = no; });
lost.catch(() => {});
self.fetch = (what, how) => load(what, how).catch(e => { cut(new Error('offline')); throw e; });
const load = async (what, how) => {
  const url = String(what?.url ?? what), keep = KEEP.test(url) && await self.caches?.open(LIB).catch(() => null);
  const had = keep && await keep.match(url).catch(() => null);
  if (had) return had;
  const r = await web(what, keep ? { ...how, cache: 'no-store' } : how);          // what is kept here has no need of a second copy, and may not be an old one
  if (!r.ok || !r.body || !url.startsWith(HERE)) return r;
  const parts = [], read = r.body.getReader(), headers = { 'content-type': r.headers.get('content-type') ?? '' };
  for (let p; !(p = await read.read()).done;) { parts.push(p.value); got += p.value.length; tell('load', got); }
  const all = new Blob(parts, { type: headers['content-type'] });
  if (keep) await keep.put(url, new Response(all, { headers })).catch(e => console.warn('not kept:', String(e)));
  return new Response(all, { headers });
};
const bytes = async path => {
  const r = await fetch(HERE + path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
};

const parent = path => path.slice(0, path.lastIndexOf('/')) || '/';
function put(FS, path, data) {
  FS.mkdirTree(parent(path));
  FS.writeFile(path, data);
}
// A clip as a file of Python or ffmpeg: it stays on the disk, and is read bit by bit when something asks for it
function lazy(FS, path, blob, at = blob.lastModified ?? Date.now()) {
  const on = FS.filesystems.WORKERFS;
  on.reader ??= new FileReaderSync();
  FS.mkdirTree(parent(path));
  if (FS.analyzePath(path).exists) FS.unlink(path);
  on.createNode(FS.lookupPath(parent(path)).node, path.slice(path.lastIndexOf('/') + 1), on.FILE_MODE, 0, blob, new Date(at));
}
/** What stands behind a file of Python: the blob itself, or a new one with what is in memory. type: a player goes by it, and a file on the disk does not know its own */
function blobAt(path, type = '') {
  const { node } = py.FS.lookupPath(path, { follow: true }), c = node.contents;
  return !(c instanceof Blob) ? new Blob([c.slice(0, node.usedBytes)], { type }) : type && c.type !== type ? c.slice(0, c.size, type) : c;
}

// ---------- ffmpeg ----------
async function startFFmpeg() {
  const [{ default: create }, wasm] = await Promise.all([
    import('../lib/ffmpeg/ffmpeg-core.js'),
    fetch(HERE + 'lib/ffmpeg/ffmpeg-core.wasm.gz').then(r => new Response(r.body.pipeThrough(new DecompressionStream('gzip')), { headers: { 'content-type': 'application/wasm' } }).blob()),
  ]);
  const url = URL.createObjectURL(wasm);
  const c = await create({ mainScriptUrlOrBlob: '#' + btoa(JSON.stringify({ wasmURL: url })) });
  URL.revokeObjectURL(url);
  return c;
}

// ffmpeg takes more than 100 MB, and is let go of while the heaviest work is done: listening, and writing the video. another(): a new one, when Python asks for it
let next = null;
const another = () => next ??= startFFmpeg().then(c => { core = c; }).finally(() => { next = null; });
const lighter = async () => { if (await self.caches?.match(HERE + 'lib/ffmpeg/ffmpeg-core.wasm.gz').catch(() => null)) core = null; };          // not where it would have to be downloaded again

// One command. Paths are those of Python's files: what stands after -i goes in, any other path comes out, and "-" is the bytes that are given back
function ffmpeg(list) {
  if (!core) return undefined;                               // None for Python. null would be something else there
  const args = list.toJs(), F = core.FS, P = py.FS, log = [], into = [], out = [];
  let pipe = null;
  for (let i = 0; i < args.length; i++) {
    const a = args[i], was = args[i - 1];
    if (was === '-progress') { args.splice(--i, 2); i--; continue; }
    if (a.startsWith('/') && was === '-i') {
      if (!P.analyzePath(a).exists) return { code: 1, out: new Uint8Array(), err: `${a}: No such file or directory` };
      const { node } = P.lookupPath(a, { follow: true });
      F.mkdirTree(parent(a));
      if (node.contents instanceof Blob) lazy(F, a, node.contents);
      else F.writeFile(a, node.contents.subarray(0, node.usedBytes), { canOwn: true });     // the same memory, not a second copy
      into.push(a);
    } else if (a.startsWith('/')) {
      F.mkdirTree(parent(a));
      out.push(a);
    } else if ((a === '-' || a === 'pipe:1') && was !== 'null') args[i] = pipe = '/tmp/pipe.out';
  }
  core.setLogger(({ type, message }) => type === 'stderr' && log.push(message));
  let code;
  try {
    code = core.exec(...args);
  } catch (e) {
    core = null;                                            // it cannot be used again. Python asks for a new one
    return { code: 134, out: new Uint8Array(), err: log.join('\n') + '\n' + e };
  } finally {
    core?.reset();
  }
  for (const f of out) if (F.analyzePath(f).exists) { put(P, f, F.readFile(f)); F.unlink(f); }
  const got = pipe && F.analyzePath(pipe).exists ? F.readFile(pipe) : new Uint8Array();
  for (const f of [...into, pipe]) if (f && F.analyzePath(f).exists) F.unlink(f);
  return { code, out: got, err: log.join('\n') };
}

// ---------- the transcription network ----------
let net = null;
async function startEar() {
  const [{ load }, model] = await Promise.all([import('./ear.js'), bytes('lib/ear/ear.bin')]);
  net = await load(model);
}
// The decoder's own weights, for the Python that searches for words
const decoder = () => Object.entries(net.W).filter(([k]) => /^[ht]\./.test(k)).map(([name, v]) => ({ name, shape: v.shape, data: v }));
const network = f => net.run(f), table = x => net.table(x);

// ---------- what the engine asks the browser to make, and Python cannot wait for (Need in site.py) ----------
const V = () => import('./video.js');
const made = new Map();                                      // finished videos, and the file that is being taken in, until Python puts them in their place
let thumb = null, free = 1e12, latest = 0;                    // latest: the recording that counts, when one was left in the middle
async function clipsOf(list) {
  const { open } = await V();
  return Promise.all(list.map(async c => Object.assign(await open(blobAt(c.file), c.cx), { frames: c.frames })));
}
const close = clips => clips.forEach(c => c.input.dispose());

const BRING = {
  async save() {},                                           // python() has just done it
  /** A picture of the site's own shelf */
  async shelf({ file, to }) { put(py.FS, to, await bytes('shelf/' + file)); },
  /** What a free picture service is asked: the only thing that goes out of this device, and there is nothing in it but the description of a picture (pictures.py, services.py).
      until: the answer comes in a stream, and this is its end */
  async fetch({ url, data, headers, method, timeout, wait, until }) {
    const body = data == null ? undefined : Uint8Array.from(data, c => c.charCodeAt(0));
    if (wait) await new Promise(ok => setTimeout(ok, 1000 * wait));
    for (let again = method === 'GET' ? 2 : 1; ;) {
      const was = left;
      try {
        const r = await web(url, { method, headers, body, signal: AbortSignal.timeout(1000 * timeout), ...QUIET });
        return void site.answered(r.status, until ? await some(r.body, until) : new Uint8Array(await r.arrayBuffer()));
      } catch (e) {
        console.warn('no answer:', new URL(url).host, String(e));
        if (hidden) await new Promise(ok => waiting.push(ok));                             // a phone cuts the connection when another app is opened
        if (!--again || left === was) return void site.answered(0, new Uint8Array());
      }
    }
  },
  ffmpeg: () => another(),
  async clip({ path }) {
    const [c] = await clipsOf([{ file: path, cx: 0.5 }]), n = Math.round((c.end - c.t0) * 30);
    close([c]);
    site.clip(path, JSON.stringify({ frames: n }));
  },
  async stills({ path, times, w, h }, what) {
    const { stills } = await V(), clips = await clipsOf(JSON.parse(site.note(path)) ?? [{ file: path, cx: 0.5 }]);
    try { site.brought(what, (await stills(clips[0], times, w, h, move)).map(i => i.data)); } finally { close(clips); }
  },
  async listen({ work }) {
    const FS = py.FS, files = {}, words = '/data/dictionary.json';
    for (const f of ['voice16.f32', 'islands.json', 'env.npy']) files[f] = FS.readFile(`${work}/${f}`);
    FS.unlink(`${work}/voice16.f32`);
    if (FS.analyzePath(words).exists) files[words] = FS.readFile(words);
    await lighter();
    const r = await (await ears()).ask('listen', { files });
    for (const [f, data] of Object.entries(r)) put(FS, `${work}/${f}`, data);
    hush();
    if (!core) another().catch(() => {});                      // it will be needed soon
  },
  async record({ key, S, clips: list, sound, cover, kbps }) {
    await lighter();
    const mine = ++latest, aac = py.FS.readFile(sound), { load, open, output, record } = await V(), clips = await clipsOf(list), media = {}, shots = new Map();
    for (const b of S.broll) media[b.file] ??= await load(blobAt(b.file), b.kind);
    for (const k of [...S.layers.map(l => l.img), S.anim?.disc]) if (k && !shots.has(k)) shots.set(k, await picture(k));
    const logo = S.anim && await open(blobAt(site.anim())), first = await createImageBitmap(blobAt(cover, 'image/jpeg')), big = crypto.randomUUID(), to = await output(disk.dir, big);
    disk.hold.add(big);
    try {
      await record(S, { clips, media, logo, cover: first, sound: aac, target: to.target, kbps, image: k => shots.get(k), tick: x => { move(); site.far(x); }, stopped: () => mine !== latest || !site.going() });
    } catch (e) { await to.drop(); throw e; } finally {
      close([...clips, ...Object.values(media).map(m => m.clip).filter(Boolean), ...(logo ? [logo] : [])]);
      for (const { pic } of [...shots.values(), ...Object.values(media), { pic: first }]) pic?.close();
    }
    const file = await to.done();
    made.set(key, file instanceof File ? Object.assign(file, { big }) : file);
  },
};
const QUIET = { credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store' };
/** A stream, up to the end of the line that holds this word */
async function some(stream, word) {
  const read = stream.getReader(), text = new TextDecoder(), parts = [];
  for (let all = '', p; !(p = await read.read()).done;) {
    parts.push(p.value);
    all += text.decode(p.value, { stream: true });
    if (all.indexOf('\n', all.indexOf(word) + 1 || all.length) > 0) break;
  }
  read.cancel().catch(() => {});
  return new Uint8Array(await new Blob(parts).arrayBuffer());
}
async function picture(key) {
  const s = site.shot(key), [png, x, y] = s.toJs();
  s.destroy();
  return { pic: await createImageBitmap(new Blob([png], { type: 'image/png' })), x, y };
}

// The transcriber: a second worker, only for as long as it is needed
let second = null;
const ears = () => second ??= (async () => {
  const had = got, w = new Worker(import.meta.url, { type: 'module' });
  const ask = connect(w, (what, v) => { if (what === 'heard') site.far(`P ${v[0]} ${v[1]}`); if (what === 'load') tell(what, had + v); });
  await ask('start', { role: 'ear' });
  return { ask, end: () => w.terminate() };
})();
function hush() { second?.then(e => e.end(), () => {}); second = null; }

// A phone may take the chip that reads and writes video away when another app is opened, with an error or without a word. Then the same thing is made again when the person is back
const CHIP = ['clip', 'stills', 'record'], waiting = [];
let hidden = false, left = 0, moved = 0;                     // is the page out of sight, how many times it was, and when the work last moved
const move = () => { moved = Date.now(); };
async function moving(work) {
  let clock, was = Date.now();
  move();
  const still = new Promise((_, no) => {
    clock = setInterval(() => {
      const now = Date.now();
      if (hidden || now - was > 5000) move(); else if (now - moved > 45e3) no(new Error('still'));           // a gap: this worker itself was asleep
      was = now;
    }, 1000);
  });
  try { return await Promise.race([work, still]); } finally { clearInterval(clock); }
}

/** One call of Python. When it asks for something, that is made and the call starts again */
async function python(name, ...args) {
  for (let again = 0; ;) {
    const r = JSON.parse(site.ask(name, ...args));
    if (!r.need) return r.ok;
    const what = JSON.parse(r.need), was = left, job = CHIP.includes(what.kind);
    if (name === 'step') await disk.save();
    try { await (job ? moving(BRING[what.kind](what, r.need)) : BRING[what.kind](what, r.need)); again = 0; } catch (e) {
      console.warn(what.kind, String(e?.stack ?? e));
      const text = `${e?.name} ${e?.message}`, taken = /reclaimed/i.test(text), why = !taken && /no room|quota/i.test(text) ? 'full' : e?.message;
      if (what.kind === 'listen') hush();
      if (job && !['full', 'stopped'].includes(why) && ++again < (taken || left > was || why === 'still' ? 4 : 2)) {
        if (hidden) await new Promise(ok => waiting.push(ok));
        continue;
      }
      if (why !== 'stopped') site.failed(r.need, WHY[why] ?? WHY[what.kind] ?? WHY.clip);
    }
    await room();
  }
}
const WHY = {
  offline: 'אין כרגע חיבור לאינטרנט, והוא דרוש בסרטון הראשון. כדאי להתחבר ולנסות שוב',
  full: 'אין מספיק מקום פנוי במכשיר הזה. כדאי לפנות מקום ולנסות שוב',
  clip: 'הדפדפן לא הצליח לקרוא את הסרטון. כדאי לנסות שוב, או לפתוח את האתר בדפדפן אחר',
  listen: 'התמלול נעצר באמצע. כדאי לסגור לשוניות אחרות ולנסות שוב',
  record: 'הכנת הסרטון נעצרה באמצע. כדאי לסגור לשוניות אחרות ולנסות שוב',
};
const room = async () => { const e = await navigator.storage?.estimate?.().catch(() => null); if (e?.quota) free = e.quota - e.usage; };

// The work itself, one step after the other. The screen is answered in between
let work = null, more = false;
function go() {
  more = true;
  work ??= (async () => {
    while (more) { more = false; await python('step'); await disk.save(); }
  })().catch(e => console.error(String(e?.stack ?? e))).finally(() => { work = null; tell('idle'); paint(20); });
}
// Pictures are made one after the other, between the answers to the screen, and wait while a clip is listened to or a video is written
let brush = 0, wet = false, sooner = false;
function paint(ms) {
  if (wet) return void (sooner = true);
  clearTimeout(brush);
  brush = setTimeout(async () => {
    if (work) return;                                        // go() calls again when it is done
    wet = true;
    const next = await python('draw').catch(e => { console.error(String(e?.stack ?? e)); return 60; });
    await disk.save();
    wet = false;
    if (sooner || next !== null) paint(sooner ? 20 : 1000 * next);
    sooner = false;
  }, ms);
}
let soon = 0;
function previews(ms) {
  soon ||= setTimeout(async () => {
    soon = 0;
    const again = await python('previews').catch(e => console.error(String(e?.stack ?? e)));
    await disk.save();
    if (again) previews(200);
  }, ms);
}

// ---------- what the screen asks for ----------
/** A request, as the screen sends it to server.py. file: what is uploaded with it. The answer: {code, json} or {code, blob} */
async function api({ method = 'GET', path, body = '' }) {
  const [code, type, file, text] = await python('request', method, path, body);
  if (method === 'POST') { await disk.save(); go(); previews(750); } else if (path.startsWith('/api/p/')) previews(10);
  return file ? { code, type, blob: blobAt(file, type) } : { code, json: JSON.parse(text || 'null') };
}
let turn = Promise.resolve();
const upload = args => turn = turn.catch(() => {}).then(async () => {                     // one after the other
  let { path, file } = args, info = null;
  const video = /\.(mp4|mov|m4v|mkv|avi|webm|3gp|mts|m2ts)$/i.test(file.name), raw = path.startsWith('/api/upload'), same = raw && await python('known', file.name, file.size);
  if (same) return { code: 200, json: { id: same, same: true } };
  if (/^image\//.test(file.type) && !/\.(jpe?g|png|webp)$/i.test(file.name)) {              // HEIC of iPhones, for example: the engine cannot open it
    const pic = await createImageBitmap(file).catch(() => { throw new Error('picture'); }), x = new OffscreenCanvas(pic.width, pic.height), name = file.name.replace(/\.\w+$/, '') + '.jpg';
    x.getContext('2d').drawImage(pic, 0, 0);
    path = path.replace(encodeURIComponent(file.name), encodeURIComponent(name));
    file = new File([await x.convertToBlob({ type: 'image/jpeg', quality: 0.93 })], name, { type: 'image/jpeg' });
  }
  if (video && !path.startsWith('/api/tunes')) {                                          // can this browser read it at all?
    const { open, stills } = await V(), c = await open(file).catch(e => { console.warn(String(e)); throw new Error('unreadable'); });
    try {
      if (!c.reads) throw new Error('unreadable');
      info = { frames: c.frames };
      if (raw) ears();                                                                    // it will be needed soon, and takes a while to load
      else {
        const k = 480 / Math.max(c.w, c.h), [im] = await stills(c, [Math.min(1, (c.end - c.t0) / 3)], Math.round(c.w * k / 2) * 2, Math.round(c.h * k / 2) * 2);
        const x = new OffscreenCanvas(im.width, im.height);
        x.getContext('2d').putImageData(im, 0, 0);
        thumb = new Uint8Array(await (await x.convertToBlob({ type: 'image/jpeg', quality: 0.85 })).arrayBuffer());
      }
    } finally { close([c]); }
  }
  await room();
  if (free < file.size + 2e8) throw new Error('full');
  made.set('up', await disk.keep(file, x => tell('copied', x)).catch(e => { console.warn(String(e)); throw new Error('full'); }));
  const r = await api({ method: 'POST', path });
  made.delete('up');
  if (raw && r.code === 200) { r.json.id = await python('arrived', r.json.name, JSON.stringify(info)); await disk.save(); go(); }
  return r;
});

// ---------- start ----------
async function start({ role = 'engine', most } = {}) {
  const t0 = performance.now(), took = {}, mark = k => { took[k] = Math.round(performance.now() - t0); }, ear = role === 'ear';
  const files = Promise.all([...(ear ? LISTEN : ENGINE).map(f => 'engine/' + f), ...(ear ? ['vocab.txt.gz'] : ASSETS).map(f => 'assets/' + f)].map(async f => [f, await bytes('source/' + f)]));
  const ready = ear || web(HERE + 'shelf/shelf.json', { cache: 'no-cache' }).then(r => r.ok ? r.text() : '').catch(() => '');
  const doors = bytes('site/site.py'), heavy = (ear ? startEar() : startFFmpeg().then(c => { core = c; })).then(() => mark(ear ? 'model' : 'ffmpeg'));
  py = await loadPyodide({
    indexURL: HERE + 'lib/pyodide/', packages: ear ? ['numpy'] : ['numpy', 'pillow'], stdout: s => console.log(s), stderr: s => console.warn(s),
    env: { HOME: '/home/web', NOGEA_LIGHT: '1', NOGEA_FFMPEG: '/nogea/ffmpeg', PYTHONDONTWRITEBYTECODE: '1', ...FOLDERS },
  });
  mark('python');
  for (const [f, data] of await files) put(py.FS, `${HOME}/${f}`, data);
  put(py.FS, '/nogea/ffmpeg', new Uint8Array());
  put(py.FS, `${HOME}/engine/site_.py`, await doors);
  py.registerJsModule('browser', {
    ffmpeg, decoder, network, table, vocab: () => net.vocab, tell: (what, json) => tell(what, JSON.parse(json)), free: () => free, thumb: () => thumb, online: () => navigator.onLine,
    drop(url, headers) { web(url, { method: 'DELETE', headers: JSON.parse(headers), ...QUIET }).catch(() => {}); },
    link(from, to) { const at = py.FS.analyzePath(from); if (!at.exists || !(at.object.contents instanceof Blob)) return false; lazy(py.FS, to, at.object.contents); return true; },
    made(key, path) { const b = made.get(key); if (b) lazy(py.FS, path, b, Date.now()); return !!b; },
  });
  py.runPython(`import sys; sys.path.insert(0, ${JSON.stringify(HOME + '/engine')}); import site_`);
  if (role === 'site') {                                     // the whole of it: what was kept on this device, and the work that was left in the middle
    await alone();
    disk = new Disk(py.FS, (path, blob, at) => lazy(py.FS, path, blob, at), Object.values(FOLDERS).filter((f, i, a) => a.indexOf(f) === i));
    await disk.open();
    await room();
    site = py.pyimport('site_');
    site.begin(most ?? 60, await ready);
    took.kept = !!(disk.dir && disk.db);
  }
  mark('engine');
  await heavy;
  mark('ready');
  if (site) {
    go();
    self.caches?.keys().then(all => all.filter(k => k.startsWith('nogea-') && k !== LIB).forEach(k => caches.delete(k)), () => {});       // files of an older version
  }
  return took;
}
/** Two tabs would write over each other's work */
const alone = () => new Promise((ok, no) => navigator.locks ? navigator.locks.request('nogea', { ifAvailable: true }, l => { if (!l) return void no(new Error('open')); ok(); return new Promise(() => {}); }) : ok());

// One transcription: the files of the work folder in, what was heard out
async function listen({ files }) {
  const W = '/data/work/';
  for (const [f, data] of Object.entries(files)) put(py.FS, f.startsWith('/') ? f : W + f, data);
  py.runPython(`site_.listen(${JSON.stringify(W)})`);
  return { 'asr.json': py.FS.readFile(W + 'asr.json'), 'ear.npz': py.FS.readFile(W + 'ear.npz') };
}

const DO = {
  /** The person went to another app, or is back */
  away({ off }) { hidden = off; if (off) left++; else waiting.splice(0).forEach(ok => ok()); },
  start: how => Promise.race([start(how), lost]),
  listen,
  api,
  upload,
  /** For the preview: the clips of a video, a caption or a logo that was drawn, the moving logo */
  clips: ({ id }) => JSON.parse(site.note(`/data/projects/${id}/work/master.mp4`)).map(c => ({ ...c, blob: blobAt(c.file) })),
  shot: async ({ key }) => picture(key),
  anim: () => blobAt(site.anim(), 'video/mp4'),
  file: ({ path }) => blobAt(path),
  /** What is heard in the preview: the sound of the cut, with the melody under it */
  sound: async ({ id, file, bed = '', gain = 0 }) => blobAt(await python('heard', id, file, bed, gain), 'audio/wav'),
  /** What takes room on this device, and freeing the room of one video */
  shelf: () => python('shelf'),
  async clear({ id }) { await python('clear', id); await disk.save(); await room(); },
  /** The big files of the transcriber, ahead of the first clip */
  async ahead() { if (await self.caches?.open(LIB).then(c => c.match(HERE + 'lib/ear/ear.bin')).catch(() => null)) return; await bytes('lib/ear/ear.bin'); },
  put: ({ path, data }) => put(py.FS, path, data),
  get: ({ path }) => py.FS.readFile(path),
  py: ({ code }) => py.runPython(code),                    // from here on: for the tests
  network: ({ f }) => network(f),
  lazy: ({ path, blob }) => lazy(py.FS, path, blob),
  async record({ S, paths, sound, kbps, name }) {
    const { open, output, record } = await V(), clips = [], to = await output(await navigator.storage.getDirectory(), name);
    for (const p of paths) clips.push(await open(blobAt(p)));
    await record(S, { clips, image: () => null, sound: py.FS.readFile(sound), target: to.target, kbps });
    return to.done();
  },
};

onmessage = async ({ data: { id, do: what, args } }) => {
  try {
    postMessage({ id, ok: await DO[what](args ?? {}) });
  } catch (e) {
    postMessage({ id, error: String(e?.message ?? e) });
  }
};
