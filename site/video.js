// The picture: the frames of a clip, one drawing function, and the writing of the finished video.
// paint() serves the preview and the final video alike, so what is seen is what comes out. Its formulas are those of source/engine/compose.py,
// and what to draw (cuts, zoom, captions, logos and their times) is the scene that the engine makes.
import * as MB from '../lib/mediabunny/mediabunny.min.mjs';

export const FPS = 30, W = 1080, H = 1920;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), EPS = 1e-6;

// ---------- a clip on the device ----------
/** What is in the file. It is read from the disk bit by bit, and never held in memory. cx: the middle of the face, for a wide clip */
export async function open(blob, cx = 0.5) {
  const input = new MB.Input({ source: new MB.BlobSource(blob), formats: [MB.MP4, MB.QTFF, MB.MATROSKA, MB.WEBM] });
  const v = await input.getPrimaryVideoTrack();
  if (!v) throw new Error('no picture in this file');
  const a = await input.getPrimaryAudioTrack(), first = await v.getFirstTimestamp();
  const t0 = Math.max(0, Math.min(first, a ? await a.getFirstTimestamp() : first)), end = await v.computeDuration();
  return { input, track: v, cx, first, t0, end, w: await v.getDisplayWidth(), h: await v.getDisplayHeight(), frames: Math.round((end - t0) * FPS), reads: await v.canDecode() };
}

/** The frames that show at these times (seconds of the clip), one after the other: each next() lets go of the one before */
export class Feed {
  constructor(clip, times) {
    this.now = null;
    this.it = new MB.VideoSampleSink(clip.track).samplesAtTimestamps(function* () { for (const t of times) yield Math.max(clip.first, clip.t0 + t); }());
  }
  async next() {
    const { value } = await this.it.next();
    if (value) { this.now?.close(); this.now = value; }
    if (!this.now) throw new Error('no frame at this time');
    return this.now;
  }
  close() { this.now?.close(); this.now = null; return this.it.return(); }
}
/** Frame k of the fixed 30 a second is the last one that starts before the middle of its place, as in ffmpeg's fps filter */
export const middle = k => (k + 0.5) / FPS - 5e-6;

/** Single frames that fill w x h around the middle of the face, with no zoom: [ImageData] */
export async function stills(clip, times, w, h, tick = () => {}) {
  const ctx = new OffscreenCanvas(w, h).getContext('2d', { alpha: false, willReadFrequently: true }), s = Math.max(w / clip.w, h / clip.h), out = [];
  const box = [clamp(clip.w * clip.cx - w / s / 2, 0, clip.w - w / s), (clip.h - h / s) / 2, w / s, h / s];
  ctx.imageSmoothingQuality = 'high';
  const order = times.map((t, i) => i).sort((a, b) => times[a] - times[b]), feed = new Feed(clip, order.map(i => times[i]));
  try {
    for (const i of order) {
      (await feed.next()).draw(ctx, ...box, 0, 0, w, h);
      out[i] = ctx.getImageData(0, 0, w, h);
      tick();
    }
  } finally { await feed.close(); }
  return out;
}

// ---------- drawing ----------
/** The part of a frame that fills the screen: 9:16 around the face, and inside it the gentle zoom of this part of the talk */
function view(clip, z, fx, fy) {
  const s = Math.max(W / clip.w, H / clip.h), w = W / s, h = H / s, x = clamp(clip.w * clip.cx - w / 2, 0, clip.w - w), y = (clip.h - h) / 2;
  if (z <= 1.0001) return [x, y, w, h];
  const left = clamp(fx - (fx + (0.5 - fx) * 0.6) / z, 0, 1 - 1 / z), top = clamp(fy - fy / z, 0, 1 - 1 / z);
  return [x + left * w, y + top * h, w / z, h / z];
}
/** The same for a picture: it moves gently, and a wide one also travels a little */
function drift(b, w, h, t) {
  const [fx, fy] = b.focus ?? [0.5, 0.45], u = clamp((t - b.start) / Math.max(0.1, b.end - b.start), 0, 1), flip = b.n % 2;
  let s = Math.max(W / w, H / h), pan = 0;
  if (b.kind === 'image') {
    const slack = Math.max(0, w * s / W - 1);
    s *= 1 + 0.075 * (flip && slack < 0.05 ? 1 - u : u);
    pan = Math.min(0.10, 0.22 * slack) * (u - 0.5) * (flip ? -1 : 1);
  }
  const vw = W / (w * s), vh = H / (h * s);
  return [clamp(fx + pan - vw / 2, 0, 1 - vw) * w, clamp(fy - vh / 2, 0, 1 - vh) * h, vw * w, vh * h];
}
const put = (ctx, pic, from, to = [0, 0, W, H]) => pic.draw ? pic.draw(ctx, ...from, ...to) : ctx.drawImage(pic, ...from, ...to);
const size = pic => pic.draw ? [pic.displayWidth, pic.displayHeight] : [pic.width, pic.height];

/** The moving logo inside its disc, while the last words are said */
let pad = null;
function logo(ctx, A, t, see) {
  const disc = see.image(A.disc)?.pic, [now, next] = see.logo ?? [];
  if (!disc || !now) return;
  const n = A.box[2] - A.box[0], ox = A.box[0] - A.x, oy = A.box[1] - A.y, p = (t - A.start) * A.speed;
  if (pad?.canvas.width !== disc.width || pad.canvas.height !== disc.height) pad = new OffscreenCanvas(disc.width, disc.height).getContext('2d');
  const fill = pic => { const [w, h] = size(pic), k = Math.min(w, h); put(pad, pic, [(w - k) / 2, (h - k) / 2, k, k], [ox, oy, n, n]); };
  pad.clearRect(0, 0, disc.width, disc.height);
  pad.drawImage(disc, 0, 0);
  pad.save();
  pad.beginPath(); pad.arc(ox + n / 2, oy + n / 2, n / 2, 0, 2 * Math.PI); pad.clip();
  fill(now);
  if (next && p > A.skip[0]) { pad.globalAlpha = Math.min(1, (p - A.skip[0]) / 0.16); fill(next); }          // softly over the part that is double in the file
  pad.restore();
  const u = clamp((t - A.start + 1 / FPS) / 0.3, 0, 1), k = 0.82 + 0.18 * (1 - (1 - u) ** 3), cx = A.x + ox + n / 2, cy = A.y + oy + n / 2;
  ctx.globalAlpha = Math.min(1, u * 1.6);
  ctx.drawImage(pad.canvas, cx - (ox + n / 2) * k, cy - (oy + n / 2) * k, disc.width * k, disc.height * k);
  ctx.globalAlpha = 1;
}

export const rollAt = (S, t) => S.broll.find(b => t >= b.start - EPS && t < b.end - EPS);
export const layersAt = (S, t) => S.layers.filter(l => t >= l.start - EPS && t < l.end - EPS);
/** Where second t of the reel comes from: [part of the talk, frame of the clip] */
export function sourceAt(S, i) {
  for (let k = 0, at = 0; k < S.segs.length; k++) { const [a, b] = S.segs[k]; if (i < at + b - a) return [k, a + i - at]; at += b - a; }
  const k = S.segs.length - 1;
  return [k, S.segs[k][1] - 1];
}
/** Which clip holds this frame, and its number inside it */
export function clipOf(clips, f) {
  let k = 0;
  while (k < clips.length - 1 && f >= clips[k].frames) f -= clips[k++].frames;
  return [clips[k], f];
}

/** One moment of the reel. S: the scene. see: what is ready for this moment: base {pic, clip}, roll, melt [next, how much], logo [now, next], image(key) -> {pic, x, y} */
export function paint(ctx, S, t, see) {
  const b = rollAt(S, t);
  if (b && see.roll) {
    const from = drift(b, ...size(see.roll), t);
    put(ctx, see.roll, from);
    if (see.melt?.[1]) { ctx.globalAlpha = see.melt[1]; put(ctx, see.melt[0], from); ctx.globalAlpha = 1; }
  } else if (see.base) { const [k] = sourceAt(S, Math.round(t * FPS)); put(ctx, see.base.pic, view(see.base.clip, ...S.plan[k])); }
  for (const l of layersAt(S, t)) {
    const img = see.image(l.img), k = Math.min(1, l.fi ? (t - l.start + 1 / FPS) / l.fi : 1, l.fo ? (l.end - t) / l.fo : 1);
    if (!img || k <= 0.003) continue;
    ctx.globalAlpha = k;
    ctx.drawImage(img.pic, img.x, img.y);
  }
  ctx.globalAlpha = 1;
  if (S.anim && t >= S.anim.start - EPS) logo(ctx, S.anim, t, see);
}

/** A picture or a clip of the person: {kind, pic} or {kind, clip}. A huge picture is made smaller once, in good quality. width: of the canvas it is for */
export async function load(blob, kind, width = W) {
  if (kind === 'video') { const clip = await open(blob); clip.gap = 1 / ((await clip.track.computePacketStats(90)).averagePacketRate || FPS); return { kind, clip }; }
  const full = await createImageBitmap(blob), k = 1.08 * width / W * Math.max(W / full.width, H / full.height);
  if (k >= 1) return { kind, pic: full };
  const pic = await createImageBitmap(full, { resizeWidth: Math.round(full.width * k), resizeHeight: Math.round(full.height * k), resizeQuality: 'high' });
  full.close();
  return { kind, pic };
}
/** The time inside an added clip: a short one is slowed a little instead of standing still, and then each of its frames melts into the next: {at, melt} */
export function inside(b, clip, t) {
  const last = Math.max(0.1, clip.end - clip.t0), speed = Math.min(1, Math.max(0.55, (last - 0.05) / (b.end - b.start))), k = Math.max(0, Math.round((t - b.start) * FPS)), melt = speed < 0.97 && 1 / clip.gap < 45;
  return { at: Math.min(last - 0.001, melt ? k / FPS * speed + 5e-6 : (k + 0.5) / FPS * speed - 5e-6), melt };
}
/** How much of the next frame is seen, as in ffmpeg's framerate filter */
export const melted = (now, next, at) => { const k = next && next.timestamp > now.timestamp ? (at - now.timestamp) / (next.timestamp - now.timestamp) : 0; return k <= 15 / 255 ? 0 : k > 240 / 255 ? 1 : k; };
/** The two times inside the moving logo: up to the part that is skipped, and after it */
export const logoTimes = (A, t) => { const p = Math.max(0, (t - A.start) * A.speed); return [middle(Math.round(Math.min(p, A.skip[0]) * FPS)), middle(Math.round(Math.max(0, p - A.skip[0] + A.skip[1]) * FPS))]; };

// ---------- the finished video ----------
/** A file in this folder of the browser's own storage to write into, or memory where there is none: {target, done() -> File or Blob, drop()} */
export async function output(dir, name) {
  try {
    const file = await dir.getFileHandle(name, { create: true }), h = await file.createSyncAccessHandle();
    h.truncate(0);
    const to = new WritableStream({ write: ({ data, position }) => { if (h.write(data, { at: position }) < data.byteLength) throw new Error('no room left'); } });
    return { target: new MB.StreamTarget(to, { chunked: true, chunkSize: 2 ** 21 }), done: () => { h.flush(); h.close(); return file.getFile(); }, drop: () => { h.close(); return dir.removeEntry(name).catch(() => {}); } };
  } catch {
    const target = new MB.BufferTarget();
    return { target, done: () => new Blob([target.buffer], { type: 'video/mp4' }), drop() {} };
  }
}

export async function codec(kbps) {
  for (const c of ['avc1.640028', 'avc1.4d0028', 'avc1.42e028']) {
    const ok = await VideoEncoder.isConfigSupported({ codec: c, width: W, height: H, bitrate: kbps * 1000, framerate: FPS }).catch(() => null);
    if (ok?.supported) return c;
  }
  throw new Error('this browser cannot write such a video');
}

/** What this browser does to the greys of a film that it draws. Safari shows them lighter, as every player of Apple does, and if they were written down that way they would
    become lighter once more. So for each value on the canvas: what the clip itself said. null: there is nothing to mend, as in Chrome. grey.mp4: 16 columns, from black to white */
export async function greys() {
  const c = await open(await (await fetch(new URL('grey.mp4', import.meta.url))).blob());
  try {
    const [im] = await stills(c, [0], 256, 256), seen = Array.from({ length: 16 }, (_, k) => im.data[4 * (256 * 128 + 16 * k + 8) + 1]);
    if (seen.every((v, k) => Math.abs(v - 17 * k) < 4) || seen.some((v, k) => v <= seen[k - 1])) return null;
    return Float32Array.from({ length: 256 }, (_, v) => { const k = seen.findIndex(s => s >= v); return k < 0 ? 255 : k ? 17 * (k - 1 + (v - seen[k - 1]) / (seen[k] - seen[k - 1])) : 0; });
  } finally { c.input.dispose(); }
}

/** The canvas as the video standard keeps it (BT.709, 16 to 235). Left to themselves, browsers choose other colours, each its own.
    The graphics chip does it, and the answer is taken two frames later, so that nobody waits for it. curve: from greys() */
export class Colors {
  constructor(canvas, curve = null) {
    const gl = this.gl = new OffscreenCanvas(W / 4, H * 1.5).getContext('webgl2', { alpha: true, premultipliedAlpha: false, antialias: false, depth: false });
    if (!gl) throw new Error('no graphics');
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, 'void main() { gl_Position = vec4(ivec2[3](ivec2(-1, -1), ivec2(3, -1), ivec2(-1, 3))[gl_VertexID], 0, 1); }'], [gl.FRAGMENT_SHADER, `precision highp float;
      uniform sampler2D pic, curve; out vec4 four;
      const vec3 Y = vec3(0.2126, 0.7152, 0.0722);
      vec3 was(vec3 p) { ${curve ? 'ivec3 k = ivec3(p * 255.0 + 0.5); return vec3(texelFetch(curve, ivec2(k.r, 0), 0).r, texelFetch(curve, ivec2(k.g, 0), 0).r, texelFetch(curve, ivec2(k.b, 0), 0).r) / 255.0;' : 'return p;'} }
      float y(int x, int r) { return (16.0 + 219.0 * dot(was(texelFetch(pic, ivec2(x, r), 0).rgb), Y)) / 255.0; }
      vec2 c(int x, int r) {                                             // one pair for four pixels
        vec3 q = was(texture(pic, vec2(float(2 * x + 1) / ${W}.0, float(2 * r + 1) / ${H}.0)).rgb);
        return (128.0 + 224.0 * vec2(q.b - dot(q, Y), q.r - dot(q, Y)) / vec2(1.8556, 1.5748)) / 255.0;
      }
      void main() {
        ivec2 at = ivec2(gl_FragCoord.xy); int x = at.x * 4, r = at.y;
        four = r < ${H} ? vec4(y(x, r), y(x + 1, r), y(x + 2, r), y(x + 3, r)) : vec4(c(at.x * 2, r - ${H}), c(at.x * 2 + 1, r - ${H}));
      }`]]) {
      const s = gl.createShader(kind);
      gl.shaderSource(s, '#version 300 es\n' + text); gl.compileShader(s); gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('graphics: ' + gl.getProgramInfoLog(p));
    gl.useProgram(p); gl.bindVertexArray(gl.createVertexArray());
    const texture = (at, soft) => {
      gl.activeTexture(at); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, soft);
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    };
    if (curve) { texture(gl.TEXTURE1, gl.NEAREST); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, 256, 1, 0, gl.RED, gl.FLOAT, curve); gl.uniform1i(gl.getUniformLocation(p, 'curve'), 1); }
    texture(gl.TEXTURE0, gl.LINEAR);
    this.canvas = canvas; this.curve = curve; this.data = new Uint8Array(W * H * 1.5); this.line = [];
    this.free = [0, 1, 2].map(() => { const b = gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, b); gl.bufferData(gl.PIXEL_PACK_BUFFER, this.data.length, gl.STREAM_READ); return b; });
  }
  /** Takes the canvas as it is now. Gives the frame that is ready, if there is one */
  push(timestamp) {
    const gl = this.gl, b = this.free.pop();
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, this.canvas);
    gl.viewport(0, 0, W / 4, H * 1.5); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, b); gl.readPixels(0, 0, W / 4, H * 1.5, gl.RGBA, gl.UNSIGNED_BYTE, 0);
    gl.flush();
    if (gl.getError()) throw new Error('graphics');
    this.line.push([b, timestamp]);
    return this.free.length ? null : this.pop();
  }
  pop() {
    if (!this.line.length) return null;
    const gl = this.gl, [b, timestamp] = this.line.shift();
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, b); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, this.data);
    this.free.push(b);
    return new VideoFrame(this.data, { format: 'NV12', codedWidth: W, codedHeight: H, timestamp: Math.round(timestamp * 1e6), duration: Math.round(1e6 / FPS), colorSpace: { primaries: 'bt709', transfer: 'bt709', matrix: 'bt709', fullRange: false } });
  }
  /** Gives the memory back now, and not whenever the browser gets to it */
  close() { this.line.length = 0; this.gl.getExtension('WEBGL_lose_context')?.loseContext(); }
}

/** The one that record() uses. Each browser and each chip has its own ways, so four colours are tried first, and if they do not come out right it is left to the browser */
export async function colorsOf(ctx) {
  let colors;
  try {
    const curve = await greys().catch(e => void console.warn('greys:', String(e))), list = [[200, 40, 60], [30, 150, 90], [255, 255, 255], [24, 24, 24]];
    colors = new Colors(ctx.canvas, curve);
    list.forEach((c, i) => { ctx.fillStyle = `rgb(${c})`; ctx.fillRect(0, i * H / 4, W, H / 4); });
    colors.push(0);
    colors.pop().close();
    for (const [i, c] of list.entries()) {
      const [r, g, b] = c.map(v => curve ? curve[v] : v), y = 0.2126 * r + 0.7152 * g + 0.0722 * b, row = (i + 0.5) * H / 4, pair = W * H + row / 2 * W + W / 2;
      if ([[row * W + W / 2, 16 + 219 * y / 255], [pair, 128 + 224 * (b - y) / 1.8556 / 255], [pair + 1, 128 + 224 * (r - y) / 1.5748 / 255]].some(([at, want]) => Math.abs(colors.data[at] - want) > 3)) throw new Error('graphics: other colours');
    }
    return colors;
  } catch (e) { console.warn(String(e)); colors?.close(); return null; }
}

/** Writes the reel: S the scene, clips the talk, media {file: load()}, image(key), sound the AAC track (bytes of an m4a).
    cover: the picture that takes the place of the very first frame, a thirtieth of a second. Nothing moves and nothing gets longer, and whoever shows a video by its first frame shows the cover */
export async function record(S, { clips, media = {}, image, cover, logo: anim, sound, target, kbps, tick = () => {}, stopped = () => false }) {
  const n = S.segs.reduce((s, [a, b]) => s + b - a, 0), ctx = new OffscreenCanvas(W, H).getContext('2d', { alpha: false });
  ctx.imageSmoothingQuality = 'high';
  const track = await new MB.Input({ source: new MB.BufferSource(sound), formats: [MB.MP4] }).getPrimaryAudioTrack();
  const packets = new MB.EncodedPacketSink(track).packets(), config = await track.getDecoderConfig();
  const out = new MB.Output({ format: new MB.Mp4OutputFormat({ fastStart: 'reserve' }), target });
  const video = new MB.VideoSampleSource({ codec: 'avc', fullCodecString: await codec(kbps), quality: new MB.Quality({ bitrate: kbps * 1000 }), keyFrameInterval: 2 });
  const audio = new MB.EncodedAudioPacketSource('aac');
  out.addVideoTrack(video, { frameRate: FPS, maximumPacketCount: n + 2 });
  out.addAudioTrack(audio, { maximumPacketCount: Math.ceil(n / FPS * 48000 / 1024) + 8 });
  await out.start();
  const colors = await colorsOf(ctx);
  const add = async frame => {
    if (!frame) return;
    const s = new MB.VideoSample(frame), fresh = cover && Math.round(s.timestamp * FPS) === 1;          // after the cover comes another picture, and it starts whole, not as a change of the cover
    try { await video.add(s, fresh ? { keyFrame: true } : undefined); } finally { s.close(); }
  };

  // The frames of the talk that are really seen, for each clip
  const seen = new Map();
  for (let i = 0; i < n; i++) if (!rollAt(S, i / FPS)) { const [c, f] = clipOf(clips, sourceAt(S, i)[1]); seen.has(c) || seen.set(c, []); seen.get(c).push(middle(f)); }
  let talk = null, extra = null, rows = null, next = await packets.next();
  try {
    for (let i = 0; i < n; i++) {
      if (stopped()) throw new Error('stopped');
      const t = i / FPS, b = rollAt(S, t), see = { image };
      if (extra && extra.of !== b) { await Promise.all(extra.feeds.map(f => f.close())); extra = null; }
      if (b) {
        const m = media[b.file], q = m.clip && inside(b, m.clip, t);
        extra ??= { of: b, feeds: !q ? [] : [0, m.clip.gap].slice(0, q.melt ? 2 : 1).map(more => new Feed(m.clip, function* () { for (let j = i; j / FPS < b.end; j++) yield inside(b, m.clip, j / FPS).at + more; }())) };
        see.roll = q ? await extra.feeds[0].next() : m.pic;
        if (q?.melt) { const next = await extra.feeds[1].next(); see.melt = [next, melted(see.roll, next, m.clip.t0 + q.at)]; }
      } else {
        const [clip] = clipOf(clips, sourceAt(S, i)[1]);
        if (talk?.of !== clip) { await talk?.feed.close(); talk = { of: clip, feed: new Feed(clip, seen.get(clip)) }; }
        see.base = { pic: await talk.feed.next(), clip };
      }
      if (S.anim && t >= S.anim.start - EPS) {
        rows ??= [0, 1].map(q => new Feed(anim, function* () { for (let j = i; j < n; j++) yield logoTimes(S.anim, j / FPS)[q]; }()));
        see.logo = [await rows[0].next(), await rows[1].next()];
      }
      paint(ctx, S, t, see);
      if (!i && cover) ctx.drawImage(cover, 0, 0, W, H);
      await add(colors ? colors.push(t) : new VideoFrame(ctx.canvas, { timestamp: Math.round(t * 1e6), duration: Math.round(1e6 / FPS) }));
      for (; !next.done && next.value.timestamp < t + 0.5; next = await packets.next()) await audio.add(next.value, { decoderConfig: config });
      if (i % 10 === 0) tick(i / n);
    }
    while (colors?.line.length) await add(colors.pop());
    for (; !next.done; next = await packets.next()) await audio.add(next.value, { decoderConfig: config });
    await out.finalize();
  } catch (e) {
    await out.cancel().catch(() => {});
    throw e;
  } finally {
    await Promise.all([talk?.feed, ...(extra?.feeds ?? []), ...(rows ?? [])].map(f => f?.close()));
    colors?.close();
  }
  tick(1);
}
