// The engine's worker: Python (Pyodide) runs source/engine as it is, and ffmpeg stands behind its subprocess calls.
// The same file also serves as the transcriber: another worker, with fewer modules and the network of ear.js, that is ended when it is done.
// A message is {id, do, args}; the answer is {id, ok} or {id, error}. While it works it also sends {tell, ...}.
import { loadPyodide } from '../lib/pyodide/pyodide.mjs';

const HERE = new URL('../', import.meta.url).href;
// The modules of source/engine that work in a browser. Not here: the server's launcher, the big transcriber and the grammar model
const MODULES = ['audio', 'brand', 'builder', 'captions', 'common', 'compose', 'cover', 'cuts', 'drive', 'ear', 'edits', 'engine', 'faces_np', 'hear', 'hebrew', 'knowledge',
  'learn', 'lexicon', 'media', 'moments', 'music', 'net', 'notes', 'paint', 'people', 'pictures', 'project', 'scenes', 'server', 'services', 'speech', 'stage', 'texts', 'w_ear', 'w_faces'];
const ENGINE = [...MODULES.map(m => m + '.py'), 'lite/cv2.py', ...['__init__', 'dates', 'gematria', 'hebrewcal', 'parshios', 'utils'].map(m => `lite/pyluach/${m}.py`), 'web/stage.css', 'web/stage.js'];
const ASSETS = ['fonts/Rubik.ttf', 'fonts/Heebo.ttf', 'logos/nogea.png', 'logos/chabad.png', 'logos/nogea.mp4', 'vocab.txt.gz', 'mtcnn.npz'];
const LISTEN = ['captions', 'common', 'ear', 'hear', 'hebrew', 'learn', 'lexicon', 'media', 'speech', 'w_ear'].map(m => m + '.py');
const HOME = '/nogea/source', FOLDERS = { NOGEA_DATA: '/data', NOGEA_SHARED: '/data', NOGEA_RAW: '/raw', NOGEA_OUT: '/out', NOGEA_MUSIC: '/tunes' };

let py = null, core = null;
const tell = (what, more) => postMessage({ tell: what, ...more });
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
function lazy(FS, path, blob) {
  const on = FS.filesystems.WORKERFS;
  on.reader ??= new FileReaderSync();
  FS.mkdirTree(parent(path));
  if (FS.analyzePath(path).exists) FS.unlink(path);
  on.createNode(FS.lookupPath(parent(path)).node, path.slice(path.lastIndexOf('/') + 1), on.FILE_MODE, 0, blob, new Date(blob.lastModified ?? Date.now()));
}
const blobAt = path => { const at = py.FS.analyzePath(path); return at.exists && at.object.contents instanceof Blob ? at.object.contents : null; };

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

// One command. Paths are those of Python's files: what stands after -i goes in, any other path comes out, and "-" is the bytes that are given back
function ffmpeg(list) {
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
    core = null;                                            // it cannot be used again; a new one is made before the next step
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

// ---------- start ----------
async function start({ role = 'engine' } = {}) {
  const t0 = performance.now(), took = {}, mark = k => { took[k] = Math.round(performance.now() - t0); }, ear = role === 'ear';
  const files = Promise.all([...(ear ? LISTEN : ENGINE).map(f => 'engine/' + f), ...(ear ? ['vocab.txt.gz'] : ASSETS).map(f => 'assets/' + f)].map(async f => [f, await bytes('source/' + f)]));
  const site = bytes('site/site.py'), heavy = (ear ? startEar() : startFFmpeg().then(c => { core = c; })).then(() => mark(ear ? 'model' : 'ffmpeg'));
  py = await loadPyodide({
    indexURL: HERE + 'lib/pyodide/', packages: ear ? ['numpy'] : ['numpy', 'pillow'], stdout: s => console.log(s), stderr: s => console.warn(s),
    env: { HOME: '/home/web', NOGEA_LIGHT: '1', NOGEA_FFMPEG: '/nogea/ffmpeg', PYTHONDONTWRITEBYTECODE: '1', ...FOLDERS },
  });
  mark('python');
  for (const [f, data] of await files) put(py.FS, `${HOME}/${f}`, data);
  put(py.FS, '/nogea/ffmpeg', new Uint8Array());
  put(py.FS, `${HOME}/engine/site_.py`, await site);
  py.registerJsModule('browser', { ffmpeg, decoder, network, table, vocab: () => net.vocab, tell: (what, json) => tell(what, { value: JSON.parse(json) }) });
  py.runPython(`import sys; sys.path.insert(0, ${JSON.stringify(HOME + '/engine')}); import site_`);
  mark('engine');
  await heavy;
  mark('ready');
  return took;
}

// One transcription: the files of the work folder in, what was heard out
async function listen({ files }) {
  const W = '/data/work/';
  for (const [f, data] of Object.entries(files)) put(py.FS, f.startsWith('/') ? f : W + f, data);
  py.runPython(`site_.listen(${JSON.stringify(W)})`);
  return { 'asr.json': py.FS.readFile(W + 'asr.json'), 'ear.npz': py.FS.readFile(W + 'ear.npz') };
}

const DO = {
  start,
  listen,
  put: ({ path, data }) => put(py.FS, path, data),
  get: ({ path }) => py.FS.readFile(path),
  py: ({ code }) => py.runPython(code),                    // from here on: for the tests
  network: ({ f }) => network(f),
  lazy: ({ path, blob }) => lazy(py.FS, path, blob),
  async record({ S, paths, sound, kbps, name }) {
    const V = await import('./video.js'), clips = [], to = await V.output(name);
    for (const p of paths) clips.push(await V.open(blobAt(p)));
    await V.record(S, { clips, image: () => null, sound: py.FS.readFile(sound), target: to.target, kbps });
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
