# -*- coding: utf-8 -*-
"""ציור הכתוביות, הלוגואים והשער בלי דפדפן, עם Pillow בלבד. אותן פעולות של stage.Stage, ואותן מידות וצבעים של web/stage.css.
בשימוש כשאין במחשב Edge או Chrome, ובעריכה מתוך הצ'אט."""
import io
import math
import re
import unicodedata
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from common import FONTS, H, W

SS = 4                                          # ציור בגודל פי ארבעה והקטנה: קצוות חלקים, ומיקום מדויק של כל אות
LANCZOS = getattr(Image, "Resampling", Image).LANCZOS
INK = (255, 255, 255)


# ---------- אותיות ----------
@lru_cache(maxsize=40)
def font(name, size, weight):
    f = ImageFont.truetype(str(FONTS / name), size, layout_engine=getattr(ImageFont, "Layout", ImageFont).BASIC if hasattr(ImageFont, "Layout") else ImageFont.LAYOUT_BASIC)
    try:
        f.set_variation_by_axes([weight])
    except (OSError, NotImplementedError):      # ספרייה ישנה בלי תמיכה בעובי משתנה: הגופן מוצג בעובי הרגיל שלו
        pass
    return f


@lru_cache(maxsize=4)
def _blank(name):
    return bytes(font(name, 100, 400).getmask("\uffff")), font(name, 100, 400).getlength("\uffff")


@lru_cache(maxsize=4000)
def face(ch):
    """באיזה גופן יש את האות הזו. None = באף אחד, ואז היא לא מצוירת כריבוע ריק."""
    if ch.isspace():
        return "Rubik.ttf"
    for n in ("Rubik.ttf", "Heebo.ttf"):
        f = font(n, 100, 400)
        if (bytes(f.getmask(ch)), f.getlength(ch)) != _blank(n):
            return n
    return None


@lru_cache(maxsize=8000)
def advance(ch, weight):
    """רוחב האות, כחלק מגודל הגופן."""
    n = face(ch)
    return font(n, 1000, weight).getlength(ch) / 1000 if n else 0.0


def clusters(text):
    """אות עם הניקוד שלה היא יחידה אחת."""
    out = []
    for c in unicodedata.normalize("NFC", text):
        if unicodedata.combining(c) and out:
            out[-1] += c
        elif unicodedata.category(c) not in ("Cf", "Cc"):
            out.append(c)
    return out


# ---------- סדר הקריאה: עברית מימין לשמאל, מספרים ולועזית משמאל לימין ----------
OPEN = {"(": ")", "[": "]", "{": "}", "<": ">", "«": "»"}
MIRROR = {**OPEN, **{v: k for k, v in OPEN.items()}}


def levels(cl):
    """רמת הכיוון של כל יחידה בפסקה עברית (כללי Unicode): 1 = מימין לשמאל, 2 = משמאל לימין."""
    T = [unicodedata.bidirectional(c[0]) or "L" for c in cl]
    T = ["R" if t in ("R", "AL") else t for t in T]
    n = len(T)
    for i in range(1, n - 1):                                 # 3.5, 1,000
        if T[i] in ("ES", "CS") and T[i - 1] == T[i + 1] == "EN":
            T[i] = "EN"
    for i in range(n):                                        # אחוז ומטבע צמודים למספר
        if T[i] == "ET":
            j = i
            while j < n and T[j] == "ET":
                j += 1
            if i and T[i - 1] == "EN" or j < n and T[j] == "EN":
                T[i:j] = ["EN"] * (j - i)
    T = ["ON" if t in ("ES", "ET", "CS", "WS", "S", "B", "BN") else t for t in T]
    strong = "R"
    for i in range(n):                                        # מספר בתוך טקסט לועזי
        if T[i] in "RL":
            strong = T[i]
        elif T[i] == "EN" and strong == "L":
            T[i] = "L"
    stack = []
    for i, c in enumerate(cl):                                # סוגריים
        if c in OPEN and T[i] == "ON":
            stack.append((i, OPEN[c]))
        elif stack and c == stack[-1][1]:
            a = stack.pop()[0]
            inside = {"R" if t == "EN" else t for t in T[a + 1:i] if t != "ON"}
            before = next((t for t in reversed(T[:a]) if t in "RL"), "R")
            if inside:
                T[a] = T[i] = "L" if inside == {"L"} and before == "L" else "R"
    i = 0
    while i < n:                                              # סימנים ורווחים לפי מה שסביבם
        if T[i] == "ON":
            j = i
            while j < n and T[j] == "ON":
                j += 1
            a = "L" if i and T[i - 1] == "L" else "R"
            b = "L" if j < n and T[j] == "L" else "R"
            T[i:j] = [a if a == b else "R"] * (j - i)
            i = j
        i += 1
    return [1 if t == "R" else 2 for t in T]


def order(lv):
    """סדר הציור משמאל לימין."""
    idx, i = list(range(len(lv))), 0
    while i < len(lv):                                        # רצפים משמאל לימין מתהפכים פעם אחת בנפרד, ואז כל השורה
        j = i
        while j < len(lv) and lv[j] == 2:
            j += 1
        idx[i:j] = idx[i:j][::-1]
        i = max(j, i + 1)
    return idx[::-1]


# ---------- שורות ----------
class Text:
    """פסקה ממורכזת: מילים עם הדגשה, חלוקה מאוזנת לשורות, וצירופים שלא נשברים."""

    def __init__(self, words, size, weight, strong, spacing, width):
        self.size, self.spacing = size, spacing
        cl, st, ends = [], [], []
        for k, w in enumerate(words):
            m = re.match(r"^(.*[^.,;:])([.,;:])$", w["t"]) if w.get("h") else None          # פיסוק אחרי מילה מודגשת נשאר לבן
            for part, hot in ((m.group(1), 1), (m.group(2), 2)) if m else ((w["t"], 1 if w.get("h") else 0),):
                for c in clusters(part):
                    cl.append(c)
                    st.append((strong if hot else weight, hot == 1))
            if k < len(words) - 1:
                cl.append(" ")
                st.append((weight, False))
                ends.append((len(cl) - 1, (w.get("g") or 0) >= 8.5))
        self.cl, self.st, self.lv = cl, st, levels(cl)
        self.w = [advance(c[0], s[0]) * size + spacing for c, s in zip(cl, st)]
        # קבוצות שאפשר לשבור ביניהן שורה
        self.groups, a = [], 0
        for i, stuck in ends:
            if not stuck:
                self.groups.append((a, i))
                a = i + 1
        self.groups.append((a, len(cl)))
        self.need = max(sum(self.w[a:b]) for a, b in self.groups)
        self.rows = self.balance(width)

    def broken(self, width):
        rows = []
        for a, b in self.groups:
            if rows and sum(self.w[rows[-1][0]:b]) <= width + 0.01:
                rows[-1] = (rows[-1][0], b)
            else:
                rows.append((a, b))
        return rows

    def balance(self, width):
        """הרוחב הקטן ביותר שנותן אותו מספר שורות: שורות שוות פחות או יותר, בלי מילה בודדת בסוף."""
        rows = self.broken(width)
        if len(rows) < 2:
            return rows
        lo, hi = 0.0, float(width)
        while hi - lo > 0.5:
            mid = (lo + hi) / 2
            if mid >= self.need and len(self.broken(mid)) <= len(rows):
                hi = mid
            else:
                lo = mid
        return self.broken(hi)

    def row_width(self, r):
        return sum(self.w[r[0]:r[1]])

    def draw(self, size, center, top, line):
        """שתי מסכות (לבן, מודגש) בגודל המבוקש. center = אמצע השורות, top = ראש השורה הראשונה, line = גובה שורה."""
        plain, hot = (Image.new("L", (size[0] * SS, size[1] * SS), 0) for _ in range(2))
        pens = ImageDraw.Draw(plain), ImageDraw.Draw(hot)
        up, down = round(0.935 * self.size), round(0.25 * self.size)
        for k, (a, b) in enumerate(self.rows):
            y = math.ceil(top + k * line + (line - up - down) / 2 + up - 0.5)          # חצי פיקסל מתעגל למעלה, כמו בדפדפן
            x = center - self.row_width((a, b)) / 2
            for i in order(self.lv[a:b]):
                i += a
                c, (weight, strong) = self.cl[i], self.st[i]
                if not c[0].isspace() and face(c[0]):
                    base = MIRROR.get(c[0], c[0]) if self.lv[i] == 1 else c[0]
                    self.glyph(pens[1 if strong else 0], base, c[1:], x * SS, y * SS, weight)
                x += self.w[i]
        return tuple(m.reduce(SS) for m in (plain, hot))

    def glyph(self, pen, base, marks, x, y, weight):
        f = font(face(base), self.size * SS, weight)
        pen.text((x, y), base, font=f, fill=255, anchor="ls")
        if not marks:
            return
        l, t, r, b = f.getbbox(base, anchor="ls")
        for m in marks:                                       # ניקוד: מתחת לאמצע האות או מעליה, בלי תלות במנוע עימוד
            if face(m) is None:
                continue
            g = font(face(m), self.size * SS, weight)
            ml, mt, mr, mb = g.getbbox(m, anchor="ls")
            mid = {"\u05c1": r - (mr - ml) / 2, "\u05c2": l + (mr - ml) / 2, "\u05b9": l}.get(m, (l + r) / 2)
            pen.text((x + mid - (ml + mr) / 2, y), m, font=g, fill=255, anchor="ls")


# ---------- צבע, צל וצורות ----------
class Canvas:
    """צבע מוכפל בשקיפות ושקיפות, כמו שדפדפן מרכיב שכבות."""

    def __init__(self, w, h, color=None):
        self.c, self.a = np.zeros((h, w, 3), np.float32), np.zeros((h, w, 1), np.float32)
        if color is not None:
            self.c[:], self.a[:] = color, 1

    def over(self, color, mask, alpha=1.0):
        """color = צבע אחיד, או תמונה בגודל הקנבס"""
        m = (np.asarray(mask, np.float32) / 255 * alpha)[..., None]
        self.c = np.asarray(color, np.float32) * m + self.c * (1 - m)
        self.a = m + self.a * (1 - m)

    def png(self):
        a = np.clip(self.a, 0, 1)
        rgb = np.where(a > 1e-4, self.c / np.maximum(a, 1e-4), 0)
        im = np.clip(np.rint(np.concatenate([rgb, a * 255], 2)), 0, 255).astype(np.uint8)
        out = io.BytesIO()
        Image.fromarray(im if a.min() < 0.999 else np.ascontiguousarray(im[..., :3])).save(out, "PNG", compress_level=1)
        return out.getvalue()


def rounded(size, box, radius):
    """מסכה של מלבן עם פינות עגולות, במקום מדויק גם בין פיקסלים."""
    m = Image.new("L", (size[0] * SS, size[1] * SS), 0)
    x0, y0, x1, y1 = (v * SS for v in box)
    ImageDraw.Draw(m).rounded_rectangle((round(x0), round(y0), round(x1) - 1, round(y1) - 1), round(radius * SS), fill=255)
    return m.reduce(SS)


def shadow(mask, dy, blur):
    """צל רך כמו ב-CSS: מוזז למטה ומטושטש."""
    return ImageChops.offset(mask, 0, dy).filter(ImageFilter.GaussianBlur(blur / 2))


def picture(src):
    im = Image.open(io.BytesIO(src) if isinstance(src, bytes) else str(src))
    return ImageOps.exif_transpose(im).convert("RGBA")


def inside(src, size, x, y, w, h=None):
    """התמונה ברוחב w (והגובה לפי היחס), במקום (x, y) בתוך אריח בגודל size. מחזיר (צבע מוכפל, שקיפות)."""
    im = picture(src)
    h = h or w * im.height / im.width
    im = im.resize((max(1, round(w * SS)), max(1, round(h * SS))), LANCZOS)
    tile = Image.new("RGBA", (size[0] * SS, size[1] * SS), (0, 0, 0, 0))
    tile.paste(im, (round(x * SS), round(y * SS)))
    q = np.asarray(tile, np.float32)
    q = np.concatenate([q[..., :3] * (q[..., 3:] / 255), q[..., 3:]], 2)
    q = q.reshape(size[1], SS, size[0], SS, 4).mean((1, 3))
    return q[..., :3], q[..., 3:] / 255


def tile(cv, x, y, size, radius, src, at, back=None, drop=(6, 22, 0.22)):
    """אריח עם פינות עגולות וצל, ובתוכו לוגו. at = (x, y, רוחב, גובה) של התמונה בתוך האריח."""
    w, h = size
    H0, W0 = cv.a.shape[:2]
    m = rounded((W0, H0), (x, y, x + w, y + h), radius)
    if drop:
        cv.over((0, 0, 0), ImageChops.subtract(shadow(m, drop[0], drop[1]), m), drop[2])
    if back:
        cv.over(back, m)
    if src:
        c, a = inside(src, size, *at)
        k = np.asarray(m, np.float32)[y:y + h, x:x + w, None] / 255
        cv.c[y:y + h, x:x + w] = c * k + cv.c[y:y + h, x:x + w] * (1 - a * k)
        cv.a[y:y + h, x:x + w] = a * k + cv.a[y:y + h, x:x + w] * (1 - a * k)


def percent(s, default):
    try:
        v = [float(q.rstrip("%")) / 100 for q in str(s).split()]
        return (v + v)[:2]
    except ValueError:
        return default


class Painter:
    """אותו ממשק של stage.Stage."""

    def __init__(self, logos, look):
        self.logo, self.look = logos, look

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def close(self):
        pass

    def caption(self, words, y=None):
        words = [w for w in words if str(w.get("t", "")).strip()]
        size = 72 if sum(len(w["t"]) + 1 for w in words) > 34 else 80
        t = Text(words, size, 700, 800, -0.5, 800)
        while t.need > 1000 and size > 40:                    # מילה אחת ארוכה מהמסך
            size -= 6
            t = Text(words, size, 700, 800, -0.5, 800)
        wide = max(t.row_width(r) for r in t.rows)
        w = wide + 80 if len(t.rows) == 1 else math.ceil(wide + 84)
        line = size * 1.2
        h = line * len(t.rows) + 44
        left, top = (W - w) / 2, (y or 1315) - h / 2
        x0, y0, x1, y1 = int(left) - 12, int(top) - 12, int(left + w) + 14, int(top + h) + 14
        cv = Canvas(x1 - x0, y1 - y0)
        box = rounded((x1 - x0, y1 - y0), (left - x0, top - y0, left + w - x0, top + h - y0), 30)
        cv.over(self.look["box"], box, 0.74)
        plain, hot = t.draw((x1 - x0, y1 - y0), W / 2 - x0, top - y0 + 20, line)
        cv.over((0, 0, 0), shadow(ImageChops.lighter(plain, hot), 2, 6), 0.35)
        cv.over(INK, plain)
        cv.over(self.look["hi"], hot)
        return cv.png(), x0, y0

    def _alone(self, x, y, size, radius, src, at, back, drop, pad=(30, 26, 30, 40)):
        """אריח לבדו, עם מקום לצל שלו."""
        x0, y0 = x - pad[0], y - pad[1]
        cv = Canvas(size[0] + pad[0] + pad[2], size[1] + pad[1] + pad[3])
        tile(cv, pad[0], pad[1], size, radius, src, at, back, drop)
        return cv.png(), x0, y0

    def corner(self, side):
        x = W - 52 - 176 if side == "right" else 52
        return self._alone(x, 176, (176, 176), 44, self.logo("nogea"), (-21.12, -22, 218.24, 218.24), None, (6, 22, 0.22), (30, 26, 30, 36))

    def closing(self, side, still=False):
        x = W - 52 - 262 if side == "right" else 52
        card = self._alone(x, 158, (262, 203), 25, self.logo("chabad"), (-18.5, -57.5, 299), INK, (6, 22, 0.24))
        still = still or not self.logo("anim")
        disc = self._alone(365, 1448, (350, 350), 175, self.logo("disc") if still else None, (-28, -29.75, 406, 406), (227, 223, 214), (10, 30, 0.34))
        return card, disc, [365, 1448, 715, 1798]

    def cover(self, photo_jpg, words, side, pos="50% 0", scale=None, origin=None):
        cv = Canvas(W, H, self.look["deep"])
        im = picture(photo_jpg)
        (px, py), (ox, oy), k = percent(pos, (0.5, 0.0)), percent(origin or "50% 30%", (0.5, 0.3)), float(scale or 1)
        s = max(W / im.width, H / im.height)
        dx, dy = (W - im.width * s) * px, (H - im.height * s) * py
        dx, dy, s = ox * W + (dx - ox * W) * k, oy * H + (dy - oy * H) * k, s * k
        x0, y0, x1, y1 = max(0, -dx / s), max(0, -dy / s), min(im.width, (W - dx) / s), min(im.height, (H - dy) / s)
        a, b, c, d = (round(v) for v in (dx + x0 * s, dy + y0 * s, dx + x1 * s, dy + y1 * s))
        q = np.asarray(im.convert("RGB").resize((c - a, d - b), LANCZOS, box=(x0, y0, x1, y1)), np.float32)
        a0, b0 = max(0, a), max(0, b)
        q = q[b0 - b:, a0 - a:][:H - b0, :W - a0]
        cv.c[b0:b0 + q.shape[0], a0:a0 + q.shape[1]] = q
        dark = np.interp((np.arange(H) + 0.5) / H, [0, 0.22, 0.42, 0.66, 1], [0.20, 0, 0, 0.80, 0.94])[:, None]
        cv.over(self.look["shade"], np.broadcast_to(dark * 255, (H, W)))
        tile(cv, W - 56 - 190 if side == "right" else 56, 262, (190, 190), 48, self.logo("nogea"), (-22.8, -23.75, 235.6, 235.6), None, (8, 28, 0.28))
        words = [w for w in words if str(w.get("t", "")).strip()]
        for size in range(168, 60, -4):
            t = Text(words, size, 900, 900, -1.5, 960)
            if size == 64 or t.need <= 961 and len(t.rows) <= 3 and round(len(t.rows) * size * 1.1) <= 430:
                break
        line = size * 1.1
        plain, hot = t.draw((W, H), W / 2, 1500 - line * len(t.rows), line)
        cv.over((0, 0, 0), shadow(ImageChops.lighter(plain, hot), 4, 22), 0.5)
        cv.over(INK, plain)
        cv.over(self.look["hi"], hot)
        cv.over(self.look["hi"], rounded((W, H), (455, 1538, 625, 1548), 5))
        tile(cv, 422, 1589, (236, 135), 22, self.logo("chabad_cover"), (-7, -48, 250), INK, None)
        return cv.png()
