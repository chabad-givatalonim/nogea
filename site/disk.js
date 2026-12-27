// What stays on this device between visits. The engine sees ordinary folders in memory. After each step, what changed in them is kept: small files
// in IndexedDB, all the changes of the step together or none, and big ones (clips, sound, finished videos) as files of the browser's own storage,
// which are read from there bit by bit and do not sit in memory.
const BIG = 2 ** 20, STEP = 2 ** 23, PASSING = /\/log(\.old)?\.txt$|\.(tmp|part)$|\.(part|tmp)\./;
const done = r => new Promise((ok, no) => { r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });

export class Disk {
  /** lazy(path, blob, at): puts a file in the folders that is read from the blob when something asks for it */
  constructor(FS, lazy, folders) { Object.assign(this, { FS, lazy, folders, known: new Map(), hold: new Set(), last: Promise.resolve(), dir: null, db: null }); }

  async open() {
    const { FS } = this, used = new Set();
    try {
      this.dir = await (await navigator.storage.getDirectory()).getDirectoryHandle('nogea', { create: true });
      const f = await this.dir.getFileHandle('try', { create: true });
      (await f.createSyncAccessHandle()).close();
      await this.dir.removeEntry('try');
    } catch { this.dir = null; }                                   // a private window, for example: everything works, and nothing is kept
    try {
      const r = indexedDB.open('nogea', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('files');
      this.db = await done(r);
    } catch { return; }
    const s = this.db.transaction('files').objectStore('files'), [paths, rows] = await Promise.all([done(s.getAllKeys()), done(s.getAll())]);
    for (const [i, path] of paths.entries()) {
      const { at, data, big } = rows[i];
      try {
        const blob = big ? Object.assign(await (await this.dir.getFileHandle(big)).getFile(), { big }) : data instanceof Blob ? data : null;
        if (blob) this.lazy(path, blob, at);
        else { FS.mkdirTree(path.slice(0, path.lastIndexOf('/'))); FS.writeFile(path, data); FS.utime(path, at, at); }
        used.add(big);
        this.known.set(path, { at, size: blob ? blob.size : data.length, big });
      } catch (e) { console.warn('lost:', path, String(e)); this.known.set(path, {}); }
    }
    if (this.dir) try { for await (const name of this.dir.keys()) if (!used.has(name)) await this.dir.removeEntry(name); } catch (e) { console.warn(String(e)); }
  }

  /** A file of the person, copied so that it stays. Where nothing can be kept, the file itself serves until the page closes */
  async keep(blob, tick = () => {}) {
    if (!this.dir) return blob;
    const big = crypto.randomUUID(), f = await this.dir.getFileHandle(big, { create: true }), h = await f.createSyncAccessHandle();
    this.hold.add(big);
    try {
      for (let at = 0; at < blob.size; at += STEP) {
        const part = new Uint8Array(await blob.slice(at, at + STEP).arrayBuffer());
        if (h.write(part, { at }) < part.length) throw new Error('full');
        tick(Math.min(1, (at + STEP) / blob.size));
      }
      h.flush();
    } catch (e) {
      h.close();
      await this.dir.removeEntry(big).catch(() => {});
      throw e;
    }
    h.close();
    return Object.assign(await f.getFile(), { big });
  }

  /** Everything that changed since the last time */
  save() { return this.last = this.last.then(() => this.write()).catch(e => { console.warn('not saved:', String(e)); this.trouble = e; }); }

  async write() {
    if (!this.db) return;
    const { FS } = this, rows = [], here = new Map();
    const walk = (dir, at) => {
      for (const [name, node] of Object.entries(dir.contents)) {
        const path = `${at}/${name}`;
        if (FS.isDir(node.mode)) walk(node, path);
        else if (!PASSING.test(path)) {
          const blob = node.contents instanceof Blob ? node.contents : null, size = blob ? blob.size : node.usedBytes, was = this.known.get(path);
          here.set(path, blob?.big);
          if (was && was.at === node.mtime && was.size === size && was.big === blob?.big) continue;
          rows.push({ path, node, at: node.mtime, size, big: blob?.big, data: blob ? (blob.big ? null : blob) : node.contents.slice(0, size) });
        }
      }
    };
    for (const f of this.folders) walk(FS.lookupPath(f).node, f);
    const gone = [...this.known.keys()].filter(p => !here.has(p));
    if (!rows.length && !gone.length) return;
    for (const r of rows) if (!r.big && r.size >= BIG && this.dir) {
      const file = await this.keep(r.data instanceof Blob ? r.data : new Blob([r.data]));
      Object.assign(r, { big: file.big, data: null });
      here.set(r.path, file.big);
      const now = FS.analyzePath(r.path);                          // the memory is let go, unless the file changed meanwhile
      if (now.exists && now.object === r.node && r.node.mtime === r.at) this.lazy(r.path, file, r.at);
    }
    const t = this.db.transaction('files', 'readwrite'), s = t.objectStore('files');
    for (const { path, at, data, big } of rows) s.put({ at, data, big }, path);
    for (const path of gone) s.delete(path);
    await new Promise((ok, no) => { t.oncomplete = ok; t.onabort = t.onerror = () => no(t.error); });
    const old = [...gone, ...rows.map(r => r.path)].map(p => this.known.get(p)?.big).filter(Boolean);
    for (const { path, at, size, big } of rows) { this.known.set(path, { at, size, big }); this.hold.delete(big); }
    for (const path of gone) this.known.delete(path);
    const used = new Set([...this.known.values()].map(k => k.big));
    for (const big of new Set(old)) if (!used.has(big) && !this.hold.has(big)) await this.dir?.removeEntry(big).catch(() => {});
  }
}
