# -*- coding: utf-8 -*-
"""What a browser has instead of a computer. The engine in source/engine runs here as it is; only the doors it goes out through are
changed: other programs, threads, the network, and the frames of the clip. Loaded first by worker.js, under the name site_.

Python cannot stop here and wait for the browser. So when the engine asks for something that only the browser can make (frames of a clip,
the transcript, the finished video), Need goes up through everything, the browser makes it, and the same step runs again. What was already
done is on the disk or in KEPT, exactly as when a computer went off in the middle of the work."""
import collections
import concurrent.futures
import copy
import functools
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import browser                                    # worker.js


# ---------- no threads: the work is done at once ----------
class Now(threading.Thread):
    def start(self):
        self.run()

    def join(self, timeout=None):
        pass


class Never:
    """threading.Timer: nothing runs long enough here to be stopped by a clock."""

    def __init__(self, *a, **k):
        pass

    def start(self):
        pass

    cancel = join = start


class Pool(concurrent.futures.Executor):
    def __init__(self, *a, **k):
        pass

    def submit(self, fn, /, *a, **k):
        f = concurrent.futures.Future()
        try:
            f.set_result(fn(*a, **k))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        return f

    def map(self, fn, *its, **k):
        return [fn(*a) for a in zip(*its)]


threading.Thread, threading.Timer, concurrent.futures.ThreadPoolExecutor = Now, Never, Pool


# ---------- what only the browser can make ----------
class Need(BaseException):
    """Not an Exception, so that no "except" of the engine stops it on its way out. line: where to tell how far the work is."""

    def __init__(self, what, line=None):
        super().__init__(what["kind"])
        self.what, self.line = json.dumps(what, sort_keys=True), line


KEPT, BROKEN, WAITING = collections.OrderedDict(), {}, SimpleNamespace(line=None, cover=b"")


def need(kind, line=None, **what):
    n = Need(dict(what, kind=kind), line)
    if n.what in BROKEN:                           # the browser tried and could not
        from common import ToolError
        raise ToolError(BROKEN.pop(n.what))
    raise n


def failed(what, why):
    BROKEN[what] = why


def keep(key, value, size=0):
    """Remembered until newer things take its place."""
    KEPT[key] = value, size
    while len(KEPT) > 1 and sum(s for _, s in KEPT.values()) > 9e7:
        KEPT.popitem(last=False)
    return value


# ---------- no other programs: only ffmpeg, in the same worker ----------
def run(cmd, stdout=None, stderr=None, capture_output=False, check=False, **k):
    cmd = [str(c) for c in cmd]
    if not cmd[0].endswith("ffmpeg"):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])
    if cmd[-5:] == ["-c", "copy", "-f", "null", "-"]:             # media.probe counts the frames by reading the whole clip. Here Mediabunny counts them
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    r = browser.ffmpeg(cmd[1:])
    if r is None or r.code == 134 and ("crash", *cmd) not in KEPT:                       # it fell, or was put away: a new one is made, once
        if r is not None:
            keep(("crash", *cmd), 1)
        need("ffmpeg")
    out, err = r.out.to_bytes(), r.err.encode()
    if check and r.code:
        raise subprocess.CalledProcessError(r.code, cmd, out, err)
    want = subprocess.PIPE
    return subprocess.CompletedProcess(cmd, r.code, out if capture_output or stdout == want else None, err if capture_output or stderr == want else None)


really_copy = shutil.copyfile


def copyfile(src, dst, **k):
    """A clip is not copied: the second name reads the same file."""
    return dst if browser.link(str(src), str(dst)) else really_copy(src, dst, **k)


subprocess.run, shutil.copyfile, os.link = run, copyfile, copyfile
shutil.disk_usage = lambda path: SimpleNamespace(total=0, used=0, free=browser.free())


# ---------- the transcriber's worker: w_ear.py as it is, and only the network itself in ear.js ----------
def listen(work):
    import numpy as np
    from pyodide.ffi import to_js

    import ear
    import w_ear
    W = {q.name: np.frombuffer(q.data.to_bytes(), np.float32).reshape(q.shape.to_py()) for q in browser.decoder()}

    def there(f, x, width):
        return np.frombuffer(f(to_js(np.ascontiguousarray(x, np.float32).reshape(-1))).to_bytes(), np.float32).reshape(-1, width).copy()

    class Net:
        def __init__(self, W):
            pass

        def run(self, f):
            return there(browser.network, f, 512)

    class Table(np.ndarray):
        """The decoder's largest table. Its product with a few rows, x @ table.T, is also done in ear.js: numpy is slow at it here."""
        T = property(lambda self: Turned())

    class Turned:
        __array_ufunc__ = None

        def __rmatmul__(self, x):
            return there(browser.table, x, len(vocab))
    vocab = browser.vocab().to_py()
    W["h.ow.w"] = W["h.ow.w"].view(Table)
    ear.load, ear.Net = lambda path: (W, vocab), Net
    w_ear.resample16 = lambda path: np.fromfile(Path(work) / "voice16.f32", np.float32)          # the engine's worker already made it
    w_ear.say = lambda stage, value: browser.tell("heard", json.dumps([stage, value]))
    sys.argv = ["w_ear.py", work]
    w_ear.main()


# ---------- settings.json of the site: the logo, the details and the words that hold for every device ----------
def logos(B):
    return [v[k] for v in (B.get(m) or {} for m in ("nogea", "chabad", "anim")) for k in ("nogea", "disc", "chabad", "chabad_cover", "file") if v.get(k)]


def general(text):
    """The engine looks here for a logo and details that came with it, for as long as nothing was changed on this device. What was saved from this
    device a moment ago is newer than what the site itself shows for a few minutes. The answer: the logo files that are still missing here."""
    import brand
    import learn
    from common import SHARED, read_json, write_json
    at = brand.KITTED = SHARED / "general"
    mine = read_json(at / "settings.json", {}) or {}
    try:
        S = json.loads(text)
        S = mine if mine.get("at", 0) > S.get("at", 0) else S
    except (ValueError, AttributeError):
        S = mine
    B, words = S.get("brand") or {}, [w for w in S.get("words") or [] if len(w) == 2]
    if S != mine or not (at / brand.FILE).exists():
        write_json(at / "settings.json", S)
        write_json(at / brand.FILE, B)
    learn.update_project("general", [(w, r, "", "") for w, r in words])          # like the corrections of one more video: what was corrected here later decides
    for f in at.iterdir():
        if f.name not in (*logos(B), "settings.json", brand.FILE):
            f.unlink()
    return [f for f in logos(B) if not (at / f).exists()]


def own():
    """The logo and details of this device, as they are saved for everybody, and where the files that they name are."""
    import brand
    return {"brand": brand.own(), "files": {f: str(brand._dir() / f) for f in logos(brand.own())}}


def follow():
    """This device goes back to what holds for everybody."""
    import brand
    shutil.rmtree(brand.HOME, ignore_errors=True)


# ---------- the engine, step by step ----------
class Shown(BaseException):
    """compose.render was reached only to know what the video would show."""


def begin(most=60):
    """The engine's modules with the browser behind their doors, and the work that was left in the middle. Called once by worker.js.
    most: MB of a finished video."""
    import cv2
    import numpy as np
    from PIL import Image

    import audio
    import brand
    import builder
    import common
    import compose
    import engine
    import media
    import music
    import paint
    import project
    import server
    import stage
    import w_faces
    from common import FFMPEG, FPS, ToolError
    common.DEFAULT_SETTINGS.update(mode="review", pics=False)               # the site never goes out for pictures

    # A clip of the work folder (master.mp4, proxy.mp4) is only a note here: which clip of the person it is. Nothing is encoded ahead
    def note(path):
        with open(path, "rb") as f:
            b = f.read(2000)
        return json.loads(b)["clips"] if b.startswith(b'{"clips"') else None

    real_text, real_frames, real_master = media._probe_text, media.sample_frames, media.make_master

    def probe_text(path):
        c = note(path)
        if c is None:
            return real_text(path)
        n = sum(q["frames"] for q in c)
        return {"duration": n / FPS, "has_audio": False, "has_video": True, "width": 1080, "height": 1920, "rotation": 0, "fps": float(FPS), "codec": "h264",
                "pix_fmt": "yuv420p", "matrix": "bt709", "primaries": "bt709", "transfer": "bt709", "nb_frames": n}

    def stills(path, times, w, h):
        """Frames of a clip, as the engine wants them: rows of blue, green, red."""
        s = os.stat(path)
        keys = [("still", str(path), s.st_mtime_ns, s.st_size, round(t, 4), w, h) for t in times]
        lack = [k[4] for k in keys if k not in KEPT]
        if lack:
            need("stills", path=str(path), times=lack, w=w, h=h)
        return [KEPT[k][0] for k in keys]

    def brought(what, pics):
        q = json.loads(what)
        s = os.stat(q["path"])
        for t, p in zip(q["times"], pics):
            im = np.frombuffer(p.to_bytes(), np.uint8).reshape(q["h"], q["w"], 4)[..., 2::-1].copy()
            keep(("still", q["path"], s.st_mtime_ns, s.st_size, t, q["w"], q["h"]), im, im.nbytes)

    def sample_frames(path, times, width=480, matrix="bt709"):
        return real_frames(path, times, width, matrix) if note(path) is None else list(zip(times, stills(path, times, width, round(width * 8 / 9) * 2)))

    middle = {}

    def make_master(sources, work, face_x=None, on_progress=None):
        middle.update(face_x or {})
        return real_master(sources, work, face_x, on_progress)

    def sound_only(cmd, total, on_progress=None, priority=0):
        """make_master asks for the picture and the sound in one command. The picture stays in the clip, and only the sound is taken out."""
        cmd = [str(c) for c in cmd]
        src, k = cmd[2], cmd.index("-an")
        Path(cmd[k + 1]).write_text(json.dumps({"clips": [{"file": src, "cx": middle.get(src, 0.5), "frames": clip(src)["frames"]}]}))
        common.run([cmd[0], "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", src] + cmd[k + 2:])

    def clip(src):
        s = os.stat(src)
        k = "clip", src, s.st_size
        return KEPT[k][0] if k in KEPT else need("clip", path=src)

    media._probe_text, media.sample_frames, media.make_master, media.ffmpeg_progress = probe_text, sample_frames, make_master, sound_only
    media.make_proxy = lambda work, on_progress=None: shutil.copyfile(Path(work) / "master.mp4", Path(work) / "proxy.mp4")

    # The other processes: the faces are found here, the transcript comes from the transcriber's worker
    class Frames:
        """What w_faces.py reads from ffmpeg, frame after frame."""

        def __init__(self, cmd, **k):
            fps, w, h = re.match(r"fps=([\d.]+),scale=(\d+):(\d+)", cmd[cmd.index("-vf") + 1]).groups()
            path = cmd[cmd.index("-i") + 1]
            n = max(1, round(media.probe(path)["duration"] * float(fps)))
            self.pics, self.k, self.stdout = stills(path, [(i + 0.5) / float(fps) for i in range(n)], int(w), int(h)), 0, self

        def read(self, size):
            self.k += 1
            if WAITING.line:
                WAITING.line("P faces %.3f" % min(1, self.k / len(self.pics)))
            return self.pics[self.k - 1][..., ::-1].tobytes() if self.k <= len(self.pics) else b""

        def wait(self, timeout=None):
            return 0
    w_faces.subprocess = SimpleNamespace(Popen=Frames, PIPE=-1, DEVNULL=-3)

    def run_worker(script, args, on_line=None, timeout=3600, cancelled=None):
        args = [str(a) for a in args]
        if script == "w_ear.py":
            media.resample16(Path(args[0]) / "voice_raw.wav").tofile(Path(args[0]) / "voice16.f32")
            need("listen", on_line, work=args[0])
        if script != "w_faces.py":
            raise ToolError("%s: not here" % script)
        WAITING.line = on_line
        sys.argv = [script, args[0], args[1], "count:18" if args[2] == "2" else args[2]]          # a quarter of a second for each, where a computer needs a tenth
        w_faces.main()
    engine.run_worker = builder.run_worker = run_worker

    # A whole cover at once takes this arithmetic more than 200 MB, and Python never gives memory back. One band after the other comes to the same
    bands, real_over, real_png = lambda x: [slice(y, y + 160) for y in range(0, len(x), 160)], paint.Canvas.over, paint.Canvas.png

    def banded(fn):
        return lambda *a: np.concatenate([fn(*(x[b] if isinstance(x, np.ndarray) else x for x in a)) for b in bands(a[0])])

    def over_it(self, color, mask, alpha=1.0):
        mask = np.asarray(mask)
        for b in bands(self.a):
            part = SimpleNamespace(c=self.c[b], a=self.a[b])
            real_over(part, color if np.ndim(color) < 2 else color[b], mask[b], alpha)
            self.c[b], self.a[b] = part.c, part.a

    def png(self):
        if len(self.a) < 1000:
            return real_png(self)
        parts = [Image.open(io.BytesIO(real_png(SimpleNamespace(c=self.c[b], a=self.a[b])))) for b in bands(self.a)]
        im, out = Image.new(max((p.mode for p in parts), key=len), (self.a.shape[1], len(self.a))), io.BytesIO()
        for p, b in zip(parts, bands(self.a)):
            im.paste(p, (0, b.start))
        im.save(out, "PNG", compress_level=1)
        return out.getvalue()
    cv2.addWeighted, cv2.cvtColor, paint.Canvas.over, paint.Canvas.png = banded(cv2.addWeighted), banded(cv2.cvtColor), over_it, png

    # Captions, logos and their times are the engine's. What is drawn is drawn once, when somebody asks to see it, and serves the preview and the video
    class Png(bytes):
        key = ""

    def painter():
        k = "painter", brand.sig()
        return KEPT[k][0] if k in KEPT else keep(k, paint.Painter(stage.logo_file, brand.look()))

    def tag(*a):
        return json.dumps([brand.sig(), *a], ensure_ascii=False)

    def closing(side, still):
        k = "closing", tag(side, still)
        return KEPT[k][0] if k in KEPT else keep(k, painter().closing(side, still))

    def shot(key):
        """(PNG, x, y) of one caption or logo. The key says what to draw."""
        what, *a = json.loads(key)[1:]
        if what == "closing":
            return closing(*a[:2])[a[2]]
        return KEPT[key][0] if key in KEPT else keep(key, getattr(painter(), what)(*a), 40000)

    class Shots:
        """stage.Stage"""

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def caption(self, words, y=None):
            return tag("caption", words, y), 0, 0

        def corner(self, side):
            return tag("corner", side), 0, 0

        def closing(self, side, still=False):
            card, disc, box = closing(side, still)
            png = Png(disc[0])
            png.key = tag("closing", side, still, 1)
            return (tag("closing", side, still, 0), 0, 0), (png, *disc[1:]), box

        def cover(self, *a):
            return painter().cover(*a)
    stage.Stage = Shots

    class Layer:
        def __init__(self, img, x, y, start, end, fade_in=0.0, fade_out=0.0):
            self.row = {"img": getattr(img, "key", img), "start": start, "end": end, "fi": fade_in, "fo": fade_out}

    class Anim(compose.Anim):
        """The engine works out the times of the moving logo. Its frames are read by whoever draws it, so here one empty frame is enough."""

        def __init__(self, info, disc, box, start, total):
            n = box[2] - box[0]
            compose.subprocess = SimpleNamespace(run=lambda *a, **k: SimpleNamespace(stdout=bytes(n * n * 3)), PIPE=-1, DEVNULL=-3)
            try:
                super().__init__(info, disc, box, start, total)
            finally:
                compose.subprocess = subprocess
            self.row = {"disc": disc[0].key, "x": self.x, "y": self.y, "box": list(box), "start": start, "speed": self.speed, "skip": list(self.skip)}

    class Opened:
        """compose.VideoClip, for an added clip: the browser opened it before it was given to the engine."""

        def __init__(self, item, size=None):
            pass

        def close(self):
            pass

    def render(master, size, segs, sound, out, *, plan, layers=(), broll=(), preview=False, on_progress=None, cancelled=None, max_mb=60):
        n = sum(b - a for a, b in segs)
        if not n:
            raise ToolError("לא נשאר מה להציג בסרטון")
        if preview:                                # the screen shows the clip itself, and only the sound is made ahead
            return os.replace(sound, out)
        S = {"segs": [list(s) for s in segs], "plan": [list(p) for p in plan], "layers": [l.row for l in layers if isinstance(l, Layer)],
             "anim": next((l.row for l in layers if isinstance(l, Anim)), None),
             "broll": [dict(b, file=str(b["file"]), kind="video" if Path(b["file"]).suffix.lower() in common.VIDEO_EXT else "image", focus=b.get("focus")) for b in sorted(broll, key=lambda b: b["start"])]}
        if peek:
            raise Shown(S)
        key = hashlib.sha1(json.dumps(S, sort_keys=True).encode() + Path(sound).read_bytes() + WAITING.cover).hexdigest()[:16]
        if not browser.made(key, str(out)):
            m4a, first = Path("/nogea/sound.m4a"), Path("/nogea/cover.jpg")         # not in the work folder: scene() empties it whenever the screen asks how the video looks
            first.write_bytes(WAITING.cover)       # the cover is the first frame of the video, because that is the one that the networks and WhatsApp show
            common.run([FFMPEG, "-y", "-v", "error", "-i", sound, "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-t", "%.4f" % (n / FPS), m4a])
            need("record", on_progress, key=key, S=S, clips=note(master), sound=str(m4a), cover=str(first), kbps=min(12000, int(most * 8000 / (n / FPS)) - 200))          # as in compose.render. max_mb is not for here: in a chat no file above 30 MB can be sent
    compose.Layer, compose.Anim, compose.VideoClip, compose.render = Layer, Anim, Opened, render

    peek, real_build = [], audio.build

    def build(work, segs, islands, dst, target=-14.0, bed=None):
        if peek:
            return None
        k = "sound", str(work), os.stat(Path(work) / "voice_clean.wav").st_mtime_ns, json.dumps([segs, target, bed and [str(bed[0]), bed[1]]])
        if k in KEPT:
            level, b = KEPT[k][0]
            Path(dst).write_bytes(b)
            return level
        level = real_build(work, segs, islands, dst, target, bed)
        b = Path(dst).read_bytes()
        return keep(k, (level, b), len(b))[0]
    audio.build = build

    # What the screen and the engine know about a video, told while the work goes on
    real_set, real_soft, all_frames, real_full = project.Project.set, project.Project.soft, project.Project.frames, server.full

    def told(p, kw):
        E = server.ENGINE
        if peek or E is None:
            return
        if E.job and E.job[1] == p.id and "progress" in kw and p.state.get("status") in ("working", "rendering"):          # a step that runs again does not go back
            p.state["progress"] = E.high = max(E.high, kw["progress"])
        now = p.id, p.state.get("status"), p.state.get("stage"), int(100 * (p.state.get("progress") or 0))
        if now != E.last and p.state.get("status"):
            E.last = now
            browser.tell("brief", json.dumps(server.brief(p), ensure_ascii=False))

    def put(self, **kw):
        real_set(self, **kw)
        told(self, kw)

    def soft(self, **kw):
        real_soft(self, **kw)
        told(self, kw)

    def frames(self, times, w):
        """All the missing ones are asked for together."""
        lack = [t for t in times if not (self.dir / "frames" / ("%d-%d.jpg" % (int(round(t * 1000)), w))).exists()]
        if lack:
            media.sample_frames(self.work / ("master.mp4" if w > 540 else "proxy.mp4"), lack, 1080 if w > 540 else w)
        return all_frames(self, times, w)

    def scene(p):
        """What the finished video would show right now: the engine's own _render, up to the place where the picture is made."""
        if not p.segs() or not (p.work / "master.mp4").exists():
            return None
        q = copy.copy(p)
        q.set = q.soft = lambda **kw: None
        q._doc = {k: v for k, v in p.doc().items() if k != "music"}
        peek.append(1)
        try:
            server.ENGINE._render(q)
        except Shown as s:
            return s.args[0]
        except ToolError as e:
            common.log("scene:", e)
        finally:
            peek.clear()

    def full(p, info=None):
        p.looked = time.time()
        return dict(real_full(p, info), scene=scene(p), here=server.ENGINE.footage(p))

    def view(cmd, **k):
        """project.add_file: a light copy of an added clip for the screen, and a picture of it. The screen plays the clip itself."""
        out = str(cmd[-1])
        if out.endswith(".view.mp4"):
            shutil.copyfile(cmd[cmd.index("-i") + 1], out)
        else:
            Path(out).write_bytes(browser.thumb().to_bytes())
    add_file = project.Project.add_file

    def add(self, path, name, **more):
        """The engine gives a .jpg and its small thumbnail one and the same name, and the thumbnail would take the place of the picture."""
        return add_file(self, path, re.sub(r"(?i)\.jpg$", ".jpeg", name), **more)
    project.Project.set, project.Project.soft, project.Project.frames, project.run, server.full, project.Project.add_file = put, soft, frames, view, full, add

    look, put_logo = brand.state, brand.put
    brand.put = lambda kind, path, name="": put_logo(kind, path, "logo" + Path(name).suffix)          # what a file is called on somebody's device is not for everybody

    def state():
        """own: something here is not as it is for everybody."""
        return dict(look(), own=brand._dir() == brand.HOME and brand.own() != (common.read_json(brand.KITTED / brand.FILE, {}) or {}))
    brand.state = state

    class Engine(engine.Engine):
        def __init__(self):
            super().__init__()
            self.job, self.high, self.last = None, 0, None
            self.cv.wait = lambda timeout=None: setattr(self, "stop", True)          # the list is empty: _loop ends instead of waiting

        def room(self, need):
            if not peek:
                engine.Engine.room(min(need, 2e8))          # the clip is already here, and no copy of it is made

        def _count(self, kind, p, do):
            """One job. It is counted, on the disk, before it starts: a phone that is short of memory closes the page, and it would close it again and again at the same step."""
            if self.job != (kind, p.id):
                self.job, self.high = (kind, p.id), 0
                real_set(p, tries=p.state.get("tries", 0) + 1)
                need("save")
            try:
                do()
            except Exception:
                real_set(p, tries=0)
                raise
            real_set(p, tries=0)

        def _process(self, p):
            def do():
                if not (p.work / "master.mp4").exists() and self.footage(p):
                    for s in p.state["sources"]:
                        clip(s)
                engine.Engine._process(self, p)
            self._count("process", p, do)

        def _render(self, p):
            do = functools.partial(super()._render, p)
            do() if peek else self._count("render", p, do)

        def cover_png(self, p, st, d):
            if peek:
                return b""
            k = "cover", p.id, tag(d["cover"], d.get("side"))
            WAITING.cover = KEPT[k][0] if k in KEPT else keep(k, super().cover_png(p, st, d))
            return WAITING.cover

        def step(self):
            """The work that waits, until nothing is left."""
            self.stop = False
            try:
                self._loop()
                self.job = None
                self.tidy()
            except Need as n:
                self.q.insert(0, self.job)
                WAITING.line = n.line
                raise
            finally:
                self.stop = False

        def previews(self):
            """_previews, once. True: something still waits."""
            due = [k for k, t in self.pv_want.items() if time.time() - t > 0.7]
            for pid in due[:1]:
                p, self.pv_busy = project.get(pid), pid
                try:
                    if p and p.has_doc() and p.segs():
                        self.make_preview(p)
                        browser.tell("brief", json.dumps(server.brief(p), ensure_ascii=False))
                except Exception:  # noqa: BLE001
                    common.log_exc("preview")
                finally:
                    self.pv_busy = None
                self.pv_want.pop(pid, None)
            return bool(self.pv_want)

        def forget(self, pid):
            """Here the clip and the finished video are the site's own copies, and they go too."""
            p = project.get(pid)
            if p and p.state.get("hidden"):
                for f in p.state.get("sources") or []:
                    Path(f).unlink(missing_ok=True)
                if p.state.get("out"):
                    shutil.rmtree(p.state["out"], ignore_errors=True)
            super().forget(pid)

        def tidy(self, whole=10):
            """The last ten finished videos stay as they are. A video that is not finished, or that was changed since, is never touched."""
            music.sweep()
            old = sorted(filter(over, project.all_projects()), key=lambda p: (not p.state.get("hidden"), p.state.get("rendered") or 0), reverse=True)[whole:]
            for p in old:
                if time.time() - getattr(p, "looked", 0) > 900:          # not while somebody looks at it
                    self.slim(p)

        def slim(self, p):
            """Of an old video what is small stays: the texts, the cover, the captions and the corrections. When its clip is chosen again, it can be edited again."""
            for m in [m["id"] for m in p.doc()["broll"] if m.get("file")]:
                p.apply({"op": "b_clear", "id": m})
            if p.doc().get("music"):
                p.apply({"op": "music", "name": ""})
            real_set(p, asleep=True, rendered_sig=p.content_sig())
            for f in belongs(p):
                if f.parent in (p.work, p.media) and (f.parent == p.media or f.name in self.REMADE + self.COPY) or f.suffix != ".json" and f.stat().st_size > (5e4 if p.dir in f.parents else 1e6):
                    f.unlink(missing_ok=True)
            common.log("slim", p.name)

    def over(p):
        """Finished, whole, and nothing was changed since."""
        return p.state.get("status") == "done" and not p.state.get("asleep") and p.state.get("rendered_sig") == p.content_sig()

    def belongs(p):
        """Everything of one video: its folder, its clip, and the finished video with its cover."""
        out = [Path(p.state["out"])] if p.state.get("out") else []
        return [f for d in [p.dir] + out for f in d.rglob("*") if f.is_file()] + [Path(f) for f in p.state.get("sources") or [] if os.path.exists(f)]

    def shelf():
        """What takes room on this device."""
        return [{"id": p.id, "name": p.name, "kind": "done" if over(p) else "old" if p.state.get("asleep") else "open", "size": sum(f.stat().st_size for f in belongs(p))} for p in project.all_projects()]

    def clear(pid):
        """The person wants the room back: of a finished video the texts stay, and any other one goes altogether."""
        p = project.get(pid)
        if over(p):
            return E.slim(p)
        real_set(p, hidden=True)
        E.forget(pid)

    def known(name, size):
        """The same clip is chosen again: its video is already here, with everything that was corrected in it."""
        sig = "%s:%d" % (common.safe_name(Path(name).name, 120), size)
        p = next((p for p in project.all_projects() if p.state.get("sig") == sig and E.footage(p)), None)
        if p and p.state.get("hidden"):
            request("POST", "/api/p/%s/unhide" % p.id, "{}")
        return p.id if p else None

    class Answer(server.Handler):
        """One request of the screen: the routes of server.py, without a server. file: the answer is this file."""

        def __init__(self, method, path, body):
            self.command, self.path, self.rfile, self.wfile = method, path, io.BytesIO(body), io.BytesIO()
            self.headers = {"Host": "localhost", "X-App": "nogea", "Content-Length": str(len(body))}
            self.code, self.type, self.file, self.close_connection = 0, "", "", False
            getattr(self, "do_" + method)()

        def send_response(self, code, message=None):
            self.code = code

        def send_header(self, key, value):
            if key == "Content-Type":
                self.type = value

        def end_headers(self):
            pass

        def send_file(self, path, cache=None):
            if not Path(path).is_file():
                return self.send(404, {"error": "לא נמצא"})
            self.code, self.file = 200, str(path)
            self.type = server.TYPES.get(Path(path).suffix.lower(), "application/octet-stream")

        def body_file(self, dst):
            if not browser.made("up", str(dst)):
                raise ToolError("ההעלאה נקטעה")

    def request(method, path, body):
        a = Answer(method, path, body.encode())
        return a.code, a.type, a.file, a.wfile.getvalue().decode()

    def arrived(name, info):
        """A clip was put in the folder. It becomes a project at once: here nothing is copied for minutes, as from a phone."""
        src = str(common.RAW_DIR / name)
        keep(("clip", src, os.stat(src).st_size), json.loads(info))
        for _ in range(8):
            E.scan()
            p = next((p for p in project.all_projects() if src in p.state.get("sources", []) and not p.state.get("hidden")), None)
            if p:
                return p.id

    def heard(pid, preview, bed, gain):
        """The sound of the preview. On a phone two players do not keep together and have no volume, so the melody is already inside."""
        work = project.get(pid).work
        f, b = work / Path(preview).name, bed and work / Path(bed).name
        if not b:
            return str(f)
        (x, sr), (y, _), out = media.read_wav(f), media.read_wav(b), Path("/nogea/heard.wav")
        x, y = np.array(x, np.float32).reshape(len(x), -1), np.asarray(y, np.float32).reshape(len(y), -1)[:len(x), :1]
        x[:len(y)] += y * gain
        media.write_wav(out, np.clip(x, -1, 1), sr)
        return str(out)

    for p in project.all_projects():               # a phone that is short of memory closes the page again and again at the same step. After three times it is better to ask than to go round
        if p.state.get("tries", 0) >= 3 and p.state.get("status") in ("queued", "working", "rendering"):
            real_set(p, tries=0, status="error", error="הדפדפן סגר את העמוד באמצע העבודה. כדאי לסגור לשוניות ואפליקציות אחרות, ולנסות שוב", failed="render" if p.state["status"] == "rendering" else "process")
    E = server.ENGINE = Engine()
    E.stop = True                                  # its endless loops end at once: step() does the work
    E.start()
    E.stop = False
    globals().update(step=E.step, previews=E.previews, going=lambda: E.job in E.q, request=request, arrived=arrived, heard=heard, shelf=shelf, clear=clear, known=known, brought=brought, shot=shot, note=lambda path: json.dumps(note(path)),
                     clip=lambda src, info: keep(("clip", src, os.stat(src).st_size), json.loads(info)) and None, anim=lambda: str(stage.logo_file("anim") or ""))


def ask(name, *a):
    """The way in for worker.js: {"ok": the answer}, or {"need": what has to be made before the same call can go on}."""
    try:
        return json.dumps({"ok": globals()[name](*a)}, ensure_ascii=False)
    except Need as n:
        return json.dumps({"need": n.what})


def far(x):
    """How far the browser is with what the job waits for: a number, or a line of w_ear.py."""
    if WAITING.line:
        WAITING.line(x)
