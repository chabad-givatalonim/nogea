// The main path without a screen: a clip goes in, the engine works through all its steps, a word is corrected, the video is approved, and a finished file comes out.
//   node tests/path.mjs <folder for results> <clip>
import { spawnSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { open, report } from './browser.mjs';

const [dir, clip] = process.argv.slice(2);
mkdirSync(dir, { recursive: true });
const b = await open();
try {
  await b.page.goto(b.url + 'tests/blank.html');
  await b.page.evaluate(() => { const i = document.createElement('input'); i.type = 'file'; i.id = 'f'; document.body.append(i); });
  await b.page.setInputFiles('#f', clip);
  const web = await b.page.evaluate(async () => {
    const { connect } = await import('../site/connect.js'), t0 = performance.now(), at = () => Math.round(performance.now() - t0), took = {}, log = [], heard = [];
    window.ask = connect(new Worker('../site/worker.js', { type: 'module' }), (what, v) => {
      if (what === 'brief') { const s = `${v.status} ${v.stage}`; if (log.at(-1)?.[1] !== s) log.push([at(), s]); heard.push(v.progress); }
    });
    const get = async path => (await ask('api', { path })).json, post = async (path, j) => { const r = await ask('api', { method: 'POST', path, body: JSON.stringify(j ?? {}) }); if (r.code !== 200) throw new Error(JSON.stringify(r.json)); return r.json; };
    const b64 = async blob => { const u = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000)); return btoa(s); };
    const until = async want => { for (;;) { const p = (await get('/api/state')).projects[0]; if (want.includes(p?.status)) return p; await new Promise(ok => setTimeout(ok, 100)); } };
    took.start = await ask('start', { role: 'site' });
    const file = document.getElementById('f').files[0];
    let t = performance.now();
    const up = await ask('upload', { path: '/api/upload?name=' + encodeURIComponent(file.name), file });
    took.upload = Math.round(performance.now() - t);
    await until(['review', 'error']);
    took.process = Math.round(performance.now() - t);
    const id = up.json.id, first = await get('/api/state'), p = await get('/api/p/' + id);
    if (!p.doc) return { up, first, p, log, took };
    // a correction, as from the screen
    t = performance.now();
    const l = p.doc.lines.find(l => !l.cut), fixed = await post(`/api/p/${id}/op`, { op: 'text', id: l.id, text: l.words.map(w => w.t).join(' ') + ' תודה' });
    took.op = Math.round(performance.now() - t);
    t = performance.now();
    await get('/api/p/' + id);
    took.look = Math.round(performance.now() - t);
    const cut = p.doc.lines.filter(l => !l.cut).at(1);
    await post(`/api/p/${id}/op`, { op: 'cut', id: cut.id, on: true });
    await new Promise(ok => setTimeout(ok, 4000));
    const after = await get('/api/p/' + id), sound = after.timeline.preview && await ask('api', { path: `/m/${id}/${after.timeline.preview}` });
    t = performance.now();
    const shot = await ask('shot', { key: after.scene.layers[1].img });
    took.shot = Math.round(performance.now() - t);
    const frame = await ask('api', { path: `/m/${id}/frame?t=${p.doc.cover.t}&w=270` });
    t = performance.now();
    await post(`/api/p/${id}/approve`, { shown: [] });
    await until(['done', 'error']);
    took.render = Math.round(performance.now() - t);
    const end = await get('/api/state'), done = end.projects[0], video = await ask('api', { path: `/out/${id}/video` }), cover = await ask('api', { path: `/out/${id}/cover` });
    return { up, log, took, p, end, after, back: heard.filter((x, i) => i && x < heard[i - 1]).length, shot: [shot.pic.width, shot.pic.height, shot.x, shot.y], sound: sound && { type: sound.type, size: sound.blob.size }, frame: await b64(frame.blob),
      video: video.blob && await b64(video.blob), cover: cover.blob && await b64(cover.blob), done };
  });
  writeFileSync(join(dir, 'path.json'), JSON.stringify({ ...web, video: undefined, cover: undefined, frame: undefined }, null, 1));
  console.log(web.log?.map(([t, s]) => `  ${(t / 1000).toFixed(1)}  ${s}`).join('\n'));
  console.log('  ms:', JSON.stringify(web.took));
  report('the clip was taken in', web.up?.code === 200 && !!web.up.json.id, web.up?.json?.name);
  report('ready for review', web.p?.state?.status === 'review', web.p?.doc ? `${web.p.doc.lines.length} lines, ${web.p.timeline.total} s, ${web.p.scene?.layers.length} drawings` : JSON.stringify(web.first ?? web.p).slice(0, 500));
  if (web.video) {
    for (const [n, d] of [['out.mp4', web.video], ['cover.jpg', web.cover], ['frame.jpg', web.frame]]) writeFileSync(join(dir, n), Buffer.from(d, 'base64'));
    const r = spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=codec_name,width,height,nb_frames,duration', '-of', 'compact', join(dir, 'out.mp4')], { encoding: 'utf8' });
    console.log(r.stdout.trim(), r.stderr);
  }
  report('finished', web.done?.status === 'done', JSON.stringify(web.done?.check ?? web.done?.error));
} finally { await b.close(); }
