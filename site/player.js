// The preview: the same paint() as the finished video, on a small canvas. The sound is the clock, and the frames are read a little ahead of it.
import * as MB from '../lib/mediabunny/mediabunny.min.mjs';
import { FPS, H, W, clipOf, inside, layersAt, load, logoTimes, melted, middle, open, paint, rollAt, sourceAt } from './video.js';

/** The frames of a clip from one time to another. fresh(): there is something new to draw. A browser may take a decoder away when nothing moved for a while, and then another one is made */
class Reader {
  constructor(clip, from, to, fresh) {
    Object.assign(this, { clip, from, to, line: [], over: false, done: false, fresh, born: Date.now() });
    this.run().catch(e => { if (this.over) return; console.warn(String(e)); this.broke = true; setTimeout(() => this.over || fresh(), 700); }).finally(() => { this.done = true; });
  }
  async run() {
    const { clip } = this;
    for await (const s of new MB.VideoSampleSink(clip.track).samples(Math.max(clip.first, clip.t0 + this.from), clip.t0 + this.to)) {
      if (this.over) { s.close(); break; }
      this.line.push(s);
      if (this.line.length === 1) this.fresh();
      while (this.line.length > 3 && !this.over) await new Promise(ok => { this.wake = ok; });
    }
  }
  /** The last frame that starts before this time, if it is here */
  at(t) {
    const { line, clip } = this;
    while (line.length > 1 && line[1].timestamp - clip.t0 <= t) line.shift().close();
    if (line.length < 4) this.wake?.();
    return line[0] ?? null;
  }
  fits(clip, t) {
    const [a, b] = [this.line[0], this.line.at(-1)].map(s => s ? s.timestamp - clip.t0 : this.from);
    return this.clip === clip && t >= a - 0.001 && t < this.to && t - b < (this.broke ? 0.02 : 0.8);
  }
  close() { this.over = true; this.wake?.(); for (const s of this.line.splice(0)) s.close(); }
}

export class Player {
  /** redraw(): something that was missing arrived. get: {clips(), shot(key), file(path), anim()} */
  constructor(canvas, get, redraw) {
    Object.assign(this, { canvas, get, redraw, ctx: canvas.getContext('2d', { alpha: false }), shots: new Map(), media: new Map(), talk: null, next: null, extra: null, clips: null, logo: null, over: false, tried: 0, S: null, t: 0 });
    this.start().catch(e => console.warn('preview:', String(e?.stack ?? e)));
  }
  async start() {
    const list = await this.get.clips(), clips = await Promise.all(list.map(async c => Object.assign(await open(c.blob, c.cx), { frames: c.frames })));
    if (this.over) return clips.forEach(c => c.input.dispose());
    this.clips = clips;
    this.redraw();
  }
  close() {
    this.over = true;
    for (const r of [this.talk, this.next, this.extra]) r?.close();
    this.clips?.forEach(c => c.input.dispose());
    this.logo?.close();
    for (const m of this.media.values()) { m?.clip?.input.dispose(); m?.pic?.close(); }
    for (const s of this.shots.values()) s.pic.close();
  }

  /** Back from another app: a phone may have taken the decoders away meanwhile */
  again() {
    for (const k of ['talk', 'next', 'extra']) { this[k]?.close(); this[k] = null; }
    this.tried = this.logo?.n ?? 0;
    this.redraw();
  }

  /** Captions and logos, drawn by the engine: the nearest to what is on the screen first */
  async fill() {
    if (this.filling) return;
    this.filling = true;
    try {
      for (;;) {
        const { S, t, shots } = this, far = l => t < l.start ? l.start - t : t > l.end ? 1000 + t - l.end : 0;
        const l = !this.over && S.layers.filter(l => !shots.has(l.img)).sort((a, b) => far(a) - far(b))[0], key = l ? l.img : S.anim && !this.over && !shots.has(S.anim.disc) ? S.anim.disc : null;
        if (!key) break;
        const s = await this.get.shot(key);
        if (this.over) { s.pic.close(); break; }
        shots.set(key, s);
        if (shots.size > 160) { const used = new Set([...this.S.layers.map(l => l.img), this.S.anim?.disc]); for (const [k, s] of shots) if (!used.has(k)) { s.pic.close(); shots.delete(k); } }
        if (layersAt(this.S, this.t).some(l => l.img === key) || key === this.S.anim?.disc) this.redraw();
      }
      const A = this.S.anim, n = A && Math.min(230, Math.ceil((A.box[2] - A.box[0]) * this.canvas.width / W));
      if (A && n > this.tried && !this.over) { this.tried = n; this.moving(n).catch(e => console.warn('preview:', String(e?.stack ?? e))); }          // it takes a while, and a caption that was just corrected does not wait for it
    } catch (e) { console.warn('preview:', String(e?.stack ?? e)); }
    this.filling = false;
  }
  /** The moving logo is short and small, so all its frames are kept ready: side by side on one sheet, n points each, as large as they are seen here */
  async moving(n) {
    const c = await open(await this.get.anim()), side = Math.min(c.w, c.h), many = Math.round((c.end - c.t0) * FPS) + 1, row = Math.floor(4000 / n), frames = [];
    const sheet = new OffscreenCanvas(n * row, n * Math.ceil(many / row)), x = sheet.getContext('2d', { alpha: false });
    x.imageSmoothingQuality = 'high';
    for await (const s of new MB.VideoSampleSink(c.track).samples()) {
      const k = Math.min(many - 1, Math.max(0, Math.round((s.timestamp - c.t0) * FPS))), ox = k % row * n, oy = Math.floor(k / row) * n;
      s.draw(x, (c.w - side) / 2, (c.h - side) / 2, side, side, ox, oy, n, n);
      frames[k] = { displayWidth: n, displayHeight: n, draw: (to, sx, sy, ...more) => to.drawImage(sheet, ox + sx, oy + sy, ...more) };
      s.close();
    }
    c.input.dispose();
    const close = () => { sheet.width = sheet.height = 0; };
    if (this.over || this.tried !== n) return close();                         // meanwhile a larger one was asked for
    this.logo?.close();
    this.logo = { n, frames, close };
    this.redraw();
  }
  file(b) {
    if (!this.media.has(b.file)) {
      this.media.set(b.file, null);
      this.get.file(b.file).then(f => load(f, b.kind, this.canvas.width)).then(m => { if (this.over) { m.clip?.input.dispose(); m.pic?.close(); } else { this.media.set(b.file, m); this.redraw(); } }).catch(e => console.warn('preview:', String(e)));
    }
    return this.media.get(b.file);
  }
  reader(name, clip, t, to) {
    const r = this[name];
    if (r?.fits(clip, t) && !(r.broke && !r.line.length)) return r.at(t);
    if (r && !r.done && !r.line.length || r?.broke && Date.now() - r.born < 600) return null;          // while a finger moves along the bar: one frame at a time, and then the newest place
    r?.close();
    this[name] = new Reader(clip, t, to, () => this.redraw());
    return null;
  }

  /** Second t of the reel. skip(key): a caption that is being changed right now, and is not drawn. false: its frame is not here yet, and the last one stays */
  show(S, t, going, skip = () => false) {
    this.S = S; this.t = t;
    this.fill();
    if (!this.clips) return false;
    const n = S.segs.reduce((s, [a, b]) => s + b - a, 0), i = Math.min(n - 1, Math.max(0, Math.floor(t * FPS + 0.01))), at = i / FPS, b = rollAt(S, at), see = { image: k => skip(k) ? null : this.shots.get(k) };
    const m = b && this.file(b);
    if (m?.clip) {
      const q = inside(b, m.clip, at), next = (see.roll = this.reader('extra', m.clip, q.at, Infinity)) && q.melt && this.extra.line[1];
      if (next) see.melt = [next, melted(see.roll, next, m.clip.t0 + q.at)];
    } else if (m) see.roll = m.pic;
    else if (this.extra) { this.extra.close(); this.extra = null; }
    const [k, f] = sourceAt(S, i), [clip, g] = clipOf(this.clips, f), end = middle(g + S.segs[k][1] - f), left = S.segs[k][1] - f;
    if (!m || left < 30) {                                                     // under a picture nobody sees the talk, until just before it comes back
      if (this.next?.fits(clip, middle(g))) { this.talk?.close(); this.talk = this.next; this.next = null; }
      const pic = this.reader('talk', clip, middle(g), end);
      if (pic) see.base = { pic, clip };
    }
    if (going && left < 36 && S.segs[k + 1]) {                                 // the next part starts to be read before the cut
      const [c, h] = clipOf(this.clips, S.segs[k + 1][0]);
      if (this.next?.clip !== c || this.next.from !== middle(h)) { this.next?.close(); this.next = new Reader(c, middle(h), middle(h + S.segs[k + 1][1] - S.segs[k + 1][0]), () => {}); }
    }
    if (S.anim && this.logo) see.logo = logoTimes(S.anim, at).map(s => { const { frames } = this.logo; return frames[Math.min(frames.length - 1, Math.floor(s * FPS))] ?? frames.findLast(Boolean); });
    if (!see.base && !see.roll) return false;
    const c = this.ctx, w = this.canvas.width / W;
    c.setTransform(w, 0, 0, w, 0, 0);
    c.imageSmoothingQuality = 'high';
    paint(c, S, at, see);
    return true;
  }
  size(w) { w = Math.min(W, Math.max(180, Math.round(w / 2) * 2)); if (this.canvas.width !== w) { this.canvas.width = w; this.canvas.height = Math.round(w * H / W); this.redraw(); } }
}
