# -*- coding: utf-8 -*-
"""הרכבת התמונה: חיתוכים, תקריב עדין על הפנים, תמונות וסרטונים משלימים, כתוביות ולוגואים."""
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from common import FFMPEG, FPS, H, LOW_PRIORITY, NO_WINDOW, VIDEO_EXT, W, ToolError, adopt, cores, cv2
from media import _matrix, is_hdr, probe

PUNCH = 1.10          # תקריב בחיתוך: מסתיר את הקפיצה
HOLD = 1.3            # לא מחליפים תקריב מהר מזה (שניות)


# ---------- תקריב ----------

def face_track(faces):
    """מרכז הפנים לאורך זמן, בלי זיהויים חריגים (יד, תמונה ברקע)."""
    S = [s for s in (faces or {}).get("samples", []) if s.get("box")]
    if not S:
        return None
    t = np.array([s["t"] for s in S])
    c = np.array([[s["box"][0] + s["box"][2] / 2, s["box"][1] + s["box"][3] / 2, s["box"][2]] for s in S])
    m = np.median(c, 0)
    ok = (np.abs(c[:, 0] - m[0]) < 0.28) & (np.abs(c[:, 1] - m[1]) < 0.16) & (c[:, 2] > 0.5 * m[2]) & (c[:, 2] < 1.9 * m[2])
    return (t[ok], c[ok]) if ok.sum() else None


def zoom_plan(segs, faces, enabled=True):
    """לכל קטע: (תקריב, מרכז x, מרכז y). מתחלף בנקודות החיתוך בלבד."""
    tr = face_track(faces)
    mid = np.median(tr[1], 0) if tr else np.array([0.5, 0.36, 0.3])
    plan, level, since = [], 0, 99.0
    for k, (a, b) in enumerate(segs):
        if tr is not None:
            near = (tr[0] >= a / FPS - 0.3) & (tr[0] <= b / FPS + 0.3)
            c = np.median(tr[1][near], 0) if near.sum() else mid
        else:
            c = mid
        if k and since >= HOLD:
            level, since = 1 - level, 0.0
        since += (b - a) / FPS
        big = c[2] * PUNCH > 0.62            # פנים קרובות מאוד – בלי תקריב נוסף
        plan.append((PUNCH if level and enabled and not big else 1.0, float(c[0]), float(c[1])))
    return plan


def _view(z, fx, fy, sw, sh, dw, dh):
    """מטריצת התמרה לתקריב."""
    if z <= 1.0001:
        return np.array([[dw / sw, 0, 0], [0, dh / sh, 0]], np.float32)
    left, top = _corner(z, fx, fy)
    sx, sy = z * dw / sw, z * dh / sh
    return np.array([[sx, 0, -left * sw * sx], [0, sy, -top * sh * sy]], np.float32)


def _corner(z, fx, fy):
    """הפינה של התקריב: הפנים נשארות במקומן, ונמשכות מעט למרכז כשיש מרווח."""
    ox = fx + (0.5 - fx) * 0.6
    return min(max(fx - ox / z, 0.0), 1 - 1 / z), min(max(fy - fy / z, 0.0), 1 - 1 / z)


def _zoom(segs, plan, sw, sh):
    """אותו תקריב בדיוק, בתוך ffmpeg: בלי OpenCV זה מהיר פי כמה. ריק = אין תקריב בסרטון."""
    at, on, xs, ys = 0, [], [], []
    for (a, b), (z, fx, fy) in zip(segs, plan):
        n, at = at, at + b - a
        if z > 1.0001:
            here, (left, top) = "between(n,%d,%d)" % (n, at - 1), _corner(PUNCH, fx, fy)
            on.append(here)
            xs.append("%s*%.2f" % (here, left * sw))
            ys.append("%s*%.2f" % (here, top * sh))
    return on and (",split[a][b];[b]crop=%d:%d:x='%s':y='%s',scale=%d:%d:flags=bicubic[c];[a][c]overlay=0:0:format=yuv420:enable='%s'"
                   % (round(sw / PUNCH / 2) * 2, round(sh / PUNCH / 2) * 2, _either(xs), _either(ys), sw, sh, _either(on))) or ""


# ---------- שכבות ----------

class Layer:
    """תמונה שקופה (כתובית/לוגו) עם זמן התחלה וסוף ודהייה קצרה."""

    def __init__(self, png, x, y, start, end, fade_in=0.0, fade_out=0.0):
        from stage import decode_png
        c, a = decode_png(png)
        x0, y0 = max(0, x), max(0, y)
        c, a = c[y0 - y: y0 - y + H - y0, x0 - x: x0 - x + W - x0], a[y0 - y: y0 - y + H - y0, x0 - x: x0 - x + W - x0]
        self.x, self.y, self.h, self.w = x0, y0, c.shape[0], c.shape[1]
        self.color = c.astype(np.float32)
        self.alpha = np.repeat(a, 3, 2).astype(np.float32)
        self.c8 = np.clip(np.rint(self.color), 0, 255).astype(np.uint8)
        self.inv8 = np.clip(np.rint((1 - self.alpha) * 255), 0, 255).astype(np.uint8)
        self.start, self.end, self.fi, self.fo = start, end, fade_in, fade_out

    def draw(self, im, t):
        if t < self.start - 1e-6 or t >= self.end - 1e-6:
            return
        k = 1.0
        if self.fi:
            k = min(k, (t - self.start + 1 / FPS) / self.fi)
        if self.fo:
            k = min(k, (self.end - t) / self.fo)
        roi = im[self.y: self.y + self.h, self.x: self.x + self.w]
        if k >= 0.999:
            cv2.multiply(roi, self.inv8, roi, 1 / 255.0)
            cv2.add(roi, self.c8, roi)
        elif k > 0.003:
            r = roi.astype(np.float32) * (1 - self.alpha * k) + self.color * k
            roi[:] = np.clip(r, 0, 255).astype(np.uint8)


def rise(t):
    """כניסה רכה של הלוגו המונפש: (שקיפות, גודל). אותה נוסחה בדיוק במסך הבדיקה (app.js)."""
    u = min(1.0, max(0.0, t / 0.3))
    return min(1.0, u * 1.6), 0.82 + 0.18 * (1 - (1 - u) ** 3)


class Anim:
    """הלוגו המונפש, בעיגול שמתחת לכתובית: נבנה בזמן המילים האחרונות, ונשאר על המסך עד סוף הסרטון."""

    def __init__(self, info, disc, box, start, total):
        from stage import decode_png
        self.c, self.a = decode_png(disc[0])
        self.x, self.y, self.start = disc[1], disc[2], start
        n, room = box[2] - box[0], total - start
        self.speed = max(1.0, info["touch"] / max(0.8, room - 0.5))         # הנגיעה בלב מגיעה לפחות חצי שנייה לפני הסוף
        self.skip = info["skip"]
        raw = subprocess.run([str(FFMPEG), "-v", "error", "-nostdin", "-i", str(info["file"]), "-an", "-vf",
                              "fps=%d,scale=%d:%d:flags=lanczos:force_original_aspect_ratio=increase,crop=%d:%d" % (FPS, n, n, n, n),
                              "-frames:v", str(int((room * self.speed + 1) * FPS)), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW).stdout
        k = len(raw) // (n * n * 3)
        if not k:
            raise ToolError("לא הצלחתי לקרוא את הלוגו המונפש")
        self.f = np.frombuffer(raw[: k * n * n * 3], np.uint8).reshape(k, n, n, 3)
        q = np.arange(n) + 0.5 - n / 2
        self.m = np.clip(n / 2 - np.hypot(q[None], q[:, None]) + 0.5, 0, 1)[..., None].astype(np.float32)
        self.ox, self.oy, self.n = box[0] - self.x, box[1] - self.y, n

    def _at(self, s):
        return self.f[min(len(self.f) - 1, int(round(s * FPS)))].astype(np.float32)

    def draw(self, im, t):
        if t < self.start - 1e-6:
            return
        p, (a0, a1) = (t - self.start) * self.speed, self.skip
        pic = self._at(min(p, a0))
        if p > a0:                                             # מעבר רך מעל הקטע הכפול שבקובץ
            w = min(1.0, (p - a0) / 0.16)
            pic = pic * (1 - w) + self._at(p - a0 + a1) * w
        op, size = rise(t - self.start + 1 / FPS)
        c = self.c.copy()
        r = c[self.oy: self.oy + self.n, self.ox: self.ox + self.n]
        r[:] = r * (1 - self.m) + pic * self.m
        a = self.a
        if size < 0.999:
            h, w = c.shape[:2]
            cx, cy = self.ox + self.n / 2, self.oy + self.n / 2
            M = np.array([[size, 0, cx * (1 - size)], [0, size, cy * (1 - size)]], np.float32)
            c, a = cv2.warpAffine(c, M, (w, h), flags=cv2.INTER_AREA), cv2.warpAffine(a, M, (w, h), flags=cv2.INTER_AREA)[..., None]
        roi = im[self.y: self.y + c.shape[0], self.x: self.x + c.shape[1]]
        roi[:] = np.clip(roi * (1 - a * op) + c * op, 0, 255).astype(np.uint8)


# ---------- תמונות וסרטונים משלימים ----------
def read_image(path):
    """קורא תמונה (כולל HEIC/AVIF מהטלפון) בכיוון הנכון."""
    im = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR) if str(path).lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp", ".jfif")) else None
    if im is None:
        p = subprocess.run([str(FFMPEG), "-v", "error", "-nostdin", "-i", str(path), "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        im = cv2.imdecode(np.frombuffer(p.stdout, np.uint8), cv2.IMREAD_COLOR) if p.stdout else None
    if im is None:
        raise ToolError("לא הצלחתי לפתוח את התמונה")
    return im


class ImageClip:
    """תמונה בתנועה עדינה: התקרבות איטית, ובתמונה רחבה – גם מעבר איטי לרוחבה."""

    def __init__(self, item):
        im = read_image(item["file"])
        h, w = im.shape[:2]
        self.fx, self.fy = item.get("focus") or [0.5, 0.45]
        s = max(W / w, H / h)
        k = 1.08 * s
        if k < 1:           # תמונה ענקית: מקטינים פעם אחת באיכות גבוהה
            im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            h, w = im.shape[:2]
            s = max(W / w, H / h)
        self.im, self.w, self.h, self.s = im, w, h, s
        self.t0, self.t1 = item["start"], item["end"]
        self.flip = item.get("n", 0) % 2
        self.slack = max(0.0, w * s / W - 1)          # כמה תמונה יש מעבר לרוחב המסך

    def frame(self, t):
        u = min(1.0, max(0.0, (t - self.t0) / max(0.1, self.t1 - self.t0)))
        z = 1.0 + 0.075 * ((1 - u) if self.flip and self.slack < 0.05 else u)
        s = self.s * z
        pan = min(0.10, 0.22 * self.slack) * (u - 0.5) * (-1 if self.flip else 1)
        vw, vh = W / (self.w * s), H / (self.h * s)
        left = min(max(self.fx + pan - vw / 2, 0), 1 - vw)
        top = min(max(self.fy - vh / 2, 0), 1 - vh)
        m = np.array([[s, 0, -left * self.w * s], [0, s, -top * self.h * s]], np.float32)
        return cv2.warpAffine(self.im, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def close(self):
        pass


class Ahead:
    """אותה תמונה נעה, כמה פריימים קדימה במקביל: בלי OpenCV כל פריים לוקח כעשירית שנייה."""

    def __init__(self, item):
        self.clip, self.n, self.q = ImageClip(item), min(4, cores()), {}
        self.pool = ThreadPoolExecutor(self.n)

    def frame(self, t):
        k = int(round(t * FPS))
        for j in range(k, k + 2 * self.n):
            if j not in self.q and (j == k or j / FPS < self.clip.t1):
                self.q[j] = self.pool.submit(self.clip.frame, j / FPS)
        return self.q.pop(k).result()

    def close(self):
        for f in self.q.values():
            f.cancel()
        self.pool.shutdown()


class VideoClip:
    """סרטון משלים: ממלא את המסך, בלי קול. קצר מדי – מואט מעט במקום להיתקע."""

    def __init__(self, item, size=(W, H)):
        self.item, self.size = item, size
        info = probe(item["file"])
        dur, need = max(0.1, info["duration"]), item["end"] - item["start"]
        speed = min(1.0, max(0.55, (dur - 0.05) / need))
        fx, fy = item.get("focus") or [0.5, 0.45]
        w, h = size
        f = ["setpts=(PTS-STARTPTS)/%.4f" % speed]
        if is_hdr(info):
            f.append("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0:param=0.35,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
            mat = "bt709"
        else:
            mat = _matrix(info)
        if speed < 0.97 and info["fps"] < 45:
            f.append("framerate=fps=%d" % FPS)
        f += ["fps=%d" % FPS, "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos:in_color_matrix=%s" % (w, h, mat),
              "crop=%d:%d:'max(0,min(iw-%d,iw*%.4f-%d))':'max(0,min(ih-%d,ih*%.4f-%d))'" % (w, h, w, fx, w // 2, h, fy, h // 2)]
        self.p = subprocess.Popen([str(FFMPEG), "-v", "error", "-nostdin", "-i", str(item["file"]), "-an", "-vf", ",".join(f),
                                   "-frames:v", str(int(need * FPS) + 3), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        self.last, self.k = None, -1

    def frame(self, t):
        want = int(round((t - self.item["start"]) * FPS))
        w, h = self.size
        while self.k < want:
            raw = self.p.stdout.read(w * h * 3)
            if len(raw) < w * h * 3:
                break
            self.last, self.k = np.frombuffer(raw, np.uint8).reshape(h, w, 3), self.k + 1
        if self.last is None:
            raise ToolError("לא הצלחתי לקרוא את הסרטון המשלים")
        return self.last.copy()

    def close(self):
        self.p.kill()
        self.p.wait()


# ---------- הרכבה ----------

def _either(parts):
    """סכום בסוגריים מאוזנים: ffmpeg לא מקבל יותר ממאה מחוברים בשורה אחת, וצילום ארוך נחתך ליותר ממאה קטעים."""
    while len(parts) > 1:
        parts = ["(%s)" % "+".join(parts[i:i + 2]) for i in range(0, len(parts), 2)]
    return parts[0]


def render(master, size, segs, audio, out, *, plan, layers=(), broll=(), preview=False, on_progress=None, cancelled=None, max_mb=60):
    """כותב את הסרטון. נגמר עם המילה האחרונה: הלוגואים של הסיום הם שכבות מעל הדיבור, בלי תוספת אחריו."""
    sw, sh = size
    dw, dh = (540, 960) if preview else (W, H)
    n_all = sum(b - a for a, b in segs)
    if not n_all:
        raise ToolError("לא נשאר מה להציג בסרטון")
    sel = _either(["between(n,%d,%d)" % (a, b - 1) for a, b in segs])
    lite = cv2.__version__ == "lite" and (sw, sh) == (dw, dh)
    vf = "select='%s'%s,scale=%d:%d:in_color_matrix=bt709:in_range=tv:out_range=pc" % (sel, _zoom(segs, plan, sw, sh) if lite else "", sw, sh)
    dec = subprocess.Popen([str(FFMPEG), "-v", "error", "-nostdin", "-i", str(master), "-an", "-vf", vf, "-fps_mode", "passthrough",
                            "-frames:v", str(n_all), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW | LOW_PRIORITY)
    rate = min(12000, int(max_mb * 8000 / (n_all / FPS)) - 200)
    q = (["-preset", "ultrafast", "-crf", "24", "-g", "15"] if preview else
         ["-preset", "fast", "-crf", "19", "-maxrate", "%dk" % rate, "-bufsize", "%dk" % (rate * 2), "-g", "60", "-profile:v", "high"])
    enc = subprocess.Popen([str(FFMPEG), "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (dw, dh), "-r", str(FPS),
                            "-i", "-", "-i", str(audio), "-map", "0:v", "-map", "1:a",
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p", "-c:v", "libx264"] + q +
                           ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                            "-c:a", "aac", "-b:a", "128k" if preview else "192k", "-ac", "2", "-ar", "48000", "-t", "%.4f" % (n_all / FPS),
                            "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW | LOW_PRIORITY)
    adopt(dec)
    adopt(enc)
    errs = [[], []]
    for p, e in ((dec, errs[0]), (enc, errs[1])):
        threading.Thread(target=lambda p=p, e=e: e.append(p.stderr.read()), daemon=True).start()
    todo = sorted(broll, key=lambda b: b["start"])
    cur = None
    nb = sw * sh * 3
    seg_of = np.concatenate([np.full(b - a, k) for k, (a, b) in enumerate(segs)])
    mats = [_view(z, fx, fy, sw, sh, dw, dh) for z, fx, fy in plan]
    same = sw == dw and sh == dh
    if lite:                                                   # התקריב כבר נעשה ב-ffmpeg
        plan = [(1.0, fx, fy) for _, fx, fy in plan]
    last = None
    try:
        for i in range(n_all):
            if cancelled and cancelled():
                raise ToolError("בוטל")
            t = i / FPS
            raw = dec.stdout.read(nb)
            if len(raw) < nb:
                if i < n_all - 3 or last is None:              # חסר פריים בודד בסוף הצילום: חוזרים על הקודם
                    raise ToolError("הצילום נגמר מוקדם מהצפוי (%d/%d)" % (i, n_all))
                im = last.copy()
            else:
                if cur and t >= cur.t_end - 1e-6:
                    cur.close()
                    cur = None
                if cur is None and todo and t >= todo[0]["start"] - 1e-6:
                    it = todo.pop(0)
                    if t < it["end"] - 0.2:
                        cur = VideoClip(it) if str(it["file"]).lower().endswith(tuple(VIDEO_EXT)) else (Ahead if lite else ImageClip)(it)
                        cur.t_end = it["end"]
                if cur is not None:
                    im = cur.frame(t)
                else:
                    src = np.frombuffer(raw, np.uint8).reshape(sh, sw, 3)
                    k = seg_of[i]
                    if same and plan[k][0] <= 1.0001:
                        im = src.copy()
                    else:
                        im = cv2.warpAffine(src, mats[k], (dw, dh), flags=cv2.INTER_LINEAR if preview or not same else cv2.INTER_CUBIC,
                                            borderMode=cv2.BORDER_REPLICATE)
                last = im
                if layers and i >= n_all - 4:
                    im = im.copy()
            for l in layers:
                l.draw(im, t)
            enc.stdin.write(im.tobytes() if not im.flags["C_CONTIGUOUS"] else memoryview(im).cast("B"))
            if on_progress and i % 15 == 0:
                on_progress(i / n_all)
        enc.stdin.close()
        enc.wait()
        if enc.returncode:
            raise ToolError("קידוד נכשל: " + b"".join(errs[1]).decode("utf-8", "replace")[-600:])
    except (BrokenPipeError, OSError) as e:
        enc.wait(5)
        raise ToolError("קידוד נכשל: %s %s" % (e, b"".join(errs[1]).decode("utf-8", "replace")[-600:]))
    finally:
        if cur:
            cur.close()
        for p in (dec, enc):
            if p.poll() is None:
                p.kill()
    if on_progress:
        on_progress(1.0)
    return n_all / FPS
