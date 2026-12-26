# -*- coding: utf-8 -*-
"""תחליף קטן ל-OpenCV: רק הפעולות שהמערכת משתמשת בהן, עם Pillow ו-numpy.
נטען רק כשאין OpenCV אמיתי (common.py מוסיף את התיקייה הזו לסוף רשימת החיפוש). אותם שמות, אותו סדר צבעים (BGR), ותוצאה זהה לעין."""
import io

import numpy as np
from PIL import Image, ImageDraw, ImageFile, ImageFilter, ImageFont, ImageOps

__version__ = "lite"
ImageFile.LOAD_TRUNCATED_IMAGES = True
_R = getattr(Image, "Resampling", Image)
IMREAD_UNCHANGED, IMREAD_GRAYSCALE, IMREAD_COLOR = -1, 0, 1
IMWRITE_JPEG_QUALITY = 1
INTER_NEAREST, INTER_LINEAR, INTER_CUBIC, INTER_AREA, INTER_LANCZOS4 = 0, 1, 2, 3, 4
BORDER_CONSTANT, BORDER_REPLICATE, BORDER_REFLECT_101 = 0, 1, 4
COLOR_RGB2GRAY, COLOR_BGR2GRAY, COLOR_BGR2LAB, COLOR_LAB2BGR = 7, 6, 44, 56
CV_32F = 5
FONT_HERSHEY_SIMPLEX, LINE_AA = 0, 16
_KIND = {INTER_NEAREST: _R.NEAREST, INTER_LINEAR: _R.BILINEAR, INTER_CUBIC: _R.BICUBIC, INTER_AREA: _R.BOX, INTER_LANCZOS4: _R.LANCZOS}


class error(Exception):
    pass


# ---------- קבצים ----------
def imdecode(buf, flags=IMREAD_COLOR):
    try:
        im = Image.open(io.BytesIO(np.asarray(buf, np.uint8).tobytes()))
        if flags != IMREAD_UNCHANGED:
            im = ImageOps.exif_transpose(im)
        deep = im.mode.startswith("I;16") or im.mode == "I"
        if deep:                                                  # 16 סיביות
            im = Image.fromarray((np.asarray(im).astype(np.uint32) >> 8).clip(0, 255).astype(np.uint8))
        if flags == IMREAD_GRAYSCALE:
            return np.array(im.convert("L"))
        clear = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        if flags == IMREAD_UNCHANGED and clear:
            return np.array(im.convert("RGBA"))[..., [2, 1, 0, 3]]
        if flags == IMREAD_UNCHANGED and im.mode == "L":
            return np.array(im)
        return np.array((im.convert("RGBA") if clear else im).convert("RGB"))[..., ::-1].copy()
    except Exception:  # noqa: BLE001 – כמו OpenCV: קובץ שלא נפתח מחזיר None
        return None


def imencode(ext, im, params=()):
    im, out = np.asarray(im), io.BytesIO()
    p = dict(zip(params[::2], params[1::2]))
    if im.dtype != np.uint8:
        im = np.clip(np.rint(im), 0, 255).astype(np.uint8)
    if im.ndim == 3:
        im = im[..., 0] if im.shape[2] == 1 else im[..., [2, 1, 0, 3][:im.shape[2]]]
    pic = Image.fromarray(np.ascontiguousarray(im))
    if ext.lower() in (".jpg", ".jpeg"):
        pic.convert("L" if pic.mode == "L" else "RGB").save(out, "JPEG", quality=int(p.get(IMWRITE_JPEG_QUALITY, 95)))
    elif ext.lower() == ".webp":
        pic.save(out, "WEBP", quality=int(p.get(64, 90)))
    else:
        pic.save(out, "PNG", compress_level=2)
    return True, np.frombuffer(out.getvalue(), np.uint8)


# ---------- גודל ומיקום ----------
def _each(im, f):
    """מפעיל f על תמונת Pillow אחת (צבע שלם), או על כל ערוץ בנפרד (מספרים עשרוניים)."""
    im = np.asarray(im)
    if im.dtype == np.uint8 and (im.ndim == 2 or im.shape[2] in (3, 4)):
        return np.array(f(Image.fromarray(np.ascontiguousarray(im))))          # עותק שאפשר לצייר עליו
    flat = im[..., None] if im.ndim == 2 else im
    out = np.stack([np.asarray(f(Image.fromarray(np.ascontiguousarray(flat[..., k], dtype=np.float32)))) for k in range(flat.shape[2])], -1)
    if im.dtype == np.uint8:
        out = np.clip(np.rint(out), 0, 255).astype(np.uint8)
    return out[..., 0] if im.ndim == 2 or im.shape[2] == 1 else out


def _axis(n, m):
    """דגימה ליניארית בלי החלקה, כמו INTER_LINEAR של OpenCV גם בהקטנה."""
    q = np.clip((np.arange(m) + 0.5) * n / m - 0.5, 0, n - 1)
    i = np.minimum(q.astype(int), max(0, n - 2))
    return i, np.minimum(i + 1, n - 1), (q - i).astype(np.float32)


def _area(q, m, axis):
    """הקטנה מדויקת לפי שטח: כל פיקסל חדש הוא ממוצע המקום שהוא מכסה."""
    q = np.moveaxis(q, axis, 0)
    n = q.shape[0]
    c = np.concatenate([np.zeros((1,) + q.shape[1:], np.float32), np.cumsum(q, 0, dtype=np.float32)])
    x = np.arange(m + 1) * (n / m)
    i = np.minimum(x.astype(int), n - 1)
    f = (x - i).astype(np.float32).reshape((-1,) + (1,) * (q.ndim - 1))
    v = c[i] * (1 - f) + c[i + 1] * f
    return np.moveaxis((v[1:] - v[:-1]) * np.float32(m / n), 0, axis)


def resize(im, dsize, dst=None, fx=0, fy=0, interpolation=INTER_LINEAR):
    im = np.asarray(im)
    h, w = im.shape[:2]
    W, H = (int(dsize[0]), int(dsize[1])) if dsize else (max(1, int(round(w * fx))), max(1, int(round(h * fy))))
    if (W, H) == (w, h):
        return im.copy()
    if interpolation == INTER_LINEAR and (W < w or H < h):
        (x0, x1, u), (y0, y1, v) = _axis(w, W), _axis(h, H)
        q = im.astype(np.float32).reshape(h, w, -1)
        r = q[y0] * (1 - v[:, None, None]) + q[y1] * v[:, None, None]
        r = r[:, x0] * (1 - u[None, :, None]) + r[:, x1] * u[None, :, None]
        r = r.reshape((H, W) + im.shape[2:])
        return np.clip(np.rint(r), 0, 255).astype(np.uint8) if im.dtype == np.uint8 else r.astype(im.dtype)
    kind = _KIND[interpolation]
    if interpolation == INTER_AREA:
        if W <= w and H <= h and (w % W or h % H) and w * h > 150000:
            return _each(im, lambda p: p.resize((W, H), _R.HAMMING))              # תמונה גדולה: מהיר פי עשרים, וההבדל לא נראה
        if W <= w and H <= h and (w % W or h % H):
            r = _area(_area(im.astype(np.float32), H, 0), W, 1)
            return np.clip(np.rint(r), 0, 255).astype(np.uint8) if im.dtype == np.uint8 else r.astype(im.dtype)
        kind = _R.BOX if W <= w and H <= h else _R.BILINEAR
    return _each(im, lambda p: p.resize((W, H), kind))


def warpAffine(im, M, dsize, dst=None, flags=INTER_LINEAR, borderMode=BORDER_CONSTANT, borderValue=0):
    """הגדלה והזזה בלבד (בלי סיבוב): כך משתמשת בזה המערכת."""
    im, M = np.asarray(im), np.asarray(M, np.float64)
    if abs(M[0, 1]) > 1e-9 or abs(M[1, 0]) > 1e-9 or M[0, 0] <= 0 or M[1, 1] <= 0:
        raise error("lite cv2: scale and shift only")
    (W, H), (h, w) = (int(dsize[0]), int(dsize[1])), im.shape[:2]
    sx, sy = M[0, 0], M[1, 1]
    left, top = -M[0, 2] / sx + 0.5 - 0.5 / sx, -M[1, 2] / sy + 0.5 - 0.5 / sy
    right, bottom = left + W / sx, top + H / sy
    if borderMode == BORDER_REPLICATE:
        px, py = max(0.0, -left, right - w), max(0.0, -top, bottom - h)
        if px <= 1.5 and right - left <= w:                       # חריגה של פחות מפיקסל: מזיזים במקום לרפד
            left = min(max(left, 0.0), w - (right - left))
            px = 0.0
        if py <= 1.5 and bottom - top <= h:
            top = min(max(top, 0.0), h - (bottom - top))
            py = 0.0
        right, bottom = left + W / sx, top + H / sy
        px, py, mode = int(np.ceil(px)), int(np.ceil(py)), {"mode": "edge"}
    else:
        px, py, mode = (int(np.ceil(max(0.0, q))) for q in (max(-left, right - w), max(-top, bottom - h), 0))
        mode = {"mode": "constant"}
    if px or py:
        im = np.pad(im, ((py, py), (px, px)) + ((0, 0),) * (im.ndim - 2), **mode)
        h, w = im.shape[:2]
        left, right, top, bottom = left + px, right + px, top + py, bottom + py
    box = (min(max(left, 0.0), w), min(max(top, 0.0), h), min(max(right, 0.0), w), min(max(bottom, 0.0), h))
    kind = _KIND[flags & 7]
    if flags & 7 == INTER_AREA:
        kind = _R.BILINEAR
    return _each(im, lambda p: p.resize((W, H), kind, box=box))


# ---------- חשבון ----------
def multiply(a, b, dst=None, scale=1.0):
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype == np.uint8 and b.dtype == np.uint8 and abs(scale * 255 - 1) < 1e-9:
        t = a.astype(np.uint16)
        t *= b
        t += 128
        t += t >> 8
        t >>= 8
        r = t.astype(np.uint8) if dst is None else t
    else:
        r = a.astype(np.float32) * b * scale
        if a.dtype == np.uint8:
            r = np.clip(np.rint(r), 0, 255).astype(np.uint8)
    if dst is None:
        return r
    dst[...] = r
    return dst


def add(a, b, dst=None):
    a, b = np.asarray(a), np.asarray(b)
    r = a + np.minimum(b, 255 - a) if a.dtype == np.uint8 and b.dtype == np.uint8 else a + b
    if dst is None:
        return r
    dst[...] = r
    return dst


def addWeighted(a, alpha, b, beta, gamma):
    r = np.asarray(a).astype(np.float32) * alpha + np.asarray(b).astype(np.float32) * beta + gamma
    return np.clip(np.rint(r), 0, 255).astype(np.uint8) if np.asarray(a).dtype == np.uint8 else r


def GaussianBlur(im, ksize, sigmaX, sigmaY=0):
    return _each(im, lambda p: p.filter(ImageFilter.GaussianBlur(sigmaX)))


def Laplacian(im, ddepth):
    q = np.pad(np.asarray(im).astype(np.float32), 1, mode="reflect")
    return q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:] - 4 * q[1:-1, 1:-1]


# ---------- צבע ----------
_TO = np.array([[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169], [0.019334, 0.119193, 0.950227]], np.float32)
_WHITE = np.array([0.950456, 1.0, 1.088754], np.float32)


def cvtColor(im, code):
    im = np.asarray(im)
    if code in (COLOR_RGB2GRAY, COLOR_BGR2GRAY):
        return np.array(Image.fromarray(np.ascontiguousarray(im if code == COLOR_RGB2GRAY else im[..., ::-1])).convert("L"))
    if code == COLOR_BGR2LAB:
        v = np.arange(256, dtype=np.float32) / 255
        lut = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(np.float32)
        q = lut[im[..., ::-1]] @ (_TO / _WHITE[:, None]).T
        f = np.where(q > 0.008856, np.cbrt(q), 7.787 * q + 16 / 116).astype(np.float32)
        y = q[..., 1]
        L = np.where(y > 0.008856, 116 * f[..., 1] - 16, 903.3 * y)
        out = np.stack([L * 2.55, 500 * (f[..., 0] - f[..., 1]) + 128, 200 * (f[..., 1] - f[..., 2]) + 128], -1)
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)
    if code == COLOR_LAB2BGR:
        q = im.astype(np.float32)
        L, a, b = q[..., 0] / 2.55, q[..., 1] - 128, q[..., 2] - 128
        fy = np.where(L <= 7.9996, 7.787 * (L / 903.3) + 16 / 116, (L + 16) / 116)
        y = np.where(L <= 7.9996, L / 903.3, fy ** 3)
        g = lambda t: np.where(t > 0.206893, t ** 3, (t - 16 / 116) / 7.787)          # noqa: E731
        rgb = np.stack([g(fy + a / 500) * _WHITE[0], y, g(fy - b / 200) * _WHITE[2]], -1) @ np.linalg.inv(_TO).T.astype(np.float32)
        t = np.linspace(0, 1, 4096, dtype=np.float32)
        lut = np.clip(np.rint(np.where(t <= 0.0031308, 12.92 * t, 1.055 * t ** (1 / 2.4) - 0.055) * 255), 0, 255).astype(np.uint8)
        return lut[np.clip(np.rint(rgb * 4095), 0, 4095).astype(np.int32)][..., ::-1].copy()
    raise error("lite cv2: color code %s" % code)


class _Clahe:
    def __init__(self, clip, grid):
        self.clip, (self.nx, self.ny) = clip, grid

    def apply(self, g):
        h, w = g.shape
        th, tw = -(-h // self.ny), -(-w // self.nx)
        p = np.pad(g, ((0, th * self.ny - h), (0, tw * self.nx - w)), mode="reflect") if (h % self.ny or w % self.nx) else g
        area = th * tw
        top = max(1, int(self.clip * area / 256))
        lut = np.zeros((self.ny, self.nx, 256), np.float32)
        for j in range(self.ny):
            for i in range(self.nx):
                n = np.bincount(p[j * th:(j + 1) * th, i * tw:(i + 1) * tw].ravel(), minlength=256)
                extra = int(np.maximum(n - top, 0).sum())
                n = np.minimum(n, top) + extra // 256
                rest = extra % 256
                if rest:
                    n[np.arange(0, 256, max(1, 256 // rest))[:rest]] += 1
                lut[j, i] = np.clip(np.rint(np.cumsum(n) * (255.0 / area)), 0, 255)
        fy, fx = np.arange(h) / th - 0.5, np.arange(w) / tw - 0.5
        y0, x0 = np.floor(fy).astype(int), np.floor(fx).astype(int)
        v, u = (fy - y0).astype(np.float32)[:, None], (fx - x0).astype(np.float32)[None]
        ya, yb, xa, xb = np.clip(y0, 0, self.ny - 1), np.clip(y0 + 1, 0, self.ny - 1), np.clip(x0, 0, self.nx - 1), np.clip(x0 + 1, 0, self.nx - 1)
        A = lambda y, x: lut[y[:, None], x[None], g]          # noqa: E731
        return np.clip(np.rint((A(ya, xa) * (1 - u) + A(ya, xb) * u) * (1 - v) + (A(yb, xa) * (1 - u) + A(yb, xb) * u) * v), 0, 255).astype(np.uint8)


def createCLAHE(clipLimit=40.0, tileGridSize=(8, 8)):
    return _Clahe(clipLimit, tileGridSize)


# ---------- כיתוב באנגלית ובמספרים, לתמונות בדיקה ----------
def putText(im, text, org, font, scale, color, thickness=1, line=LINE_AA):
    size = max(9, int(round(27 * scale)))
    try:
        f = ImageFont.load_default(size)
    except TypeError:                                             # Pillow ישן
        f = ImageFont.load_default()
    pic = Image.fromarray(np.ascontiguousarray(im))
    d = ImageDraw.Draw(pic)
    d.text((org[0], org[1] - size), str(text), font=f, fill=tuple(int(c) for c in color))
    im[...] = np.asarray(pic)
    return im
