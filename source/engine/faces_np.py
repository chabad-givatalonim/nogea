# -*- coding: utf-8 -*-
"""אותן רשתות לזיהוי פנים כמו ב-w_faces, בחשבון ישיר ובלי הספרייה הכבדה. אותה תוצאה בדיוק, פי ארבעה זמן.
בשימוש רק במחשב שאין בו torch (עריכה מצ'אט במקום אחר)."""
from pathlib import Path

import numpy as np

from common import MODELS

WEIGHTS = next((p for p in (MODELS / "face" / "mtcnn.npz", Path(__file__).resolve().parent.parent / "assets" / "mtcnn.npz") if p.exists()), None)

def soft(x):
    e = np.exp(x - x.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def pool(x, k, s=2):
    """הגדול בכל חלון, כולל חלון חלקי בקצה."""
    H, W = x.shape[2:]
    h, w = -(-(H - k) // s) + 1, -(-(W - k) // s) + 1
    x = np.pad(x, ((0, 0), (0, 0), (0, max(0, (h - 1) * s + k - H)), (0, max(0, (w - 1) * s + k - W))), constant_values=-np.inf)
    return np.lib.stride_tricks.sliding_window_view(x, (k, k), axis=(2, 3))[:, :, ::s, ::s].max((4, 5))


def shrink(x, h, w):
    """ממוצע של כל אזור: הקטנה (או הגדלה) של [ערוץ, גובה, רוחב] לגודל קבוע."""
    H, W = x.shape[1:]
    c = np.pad(x.astype(np.float64).cumsum(1).cumsum(2), ((0, 0), (1, 0), (1, 0)))
    y0, y1 = np.arange(h) * H // h, -(-(np.arange(1, h + 1) * H) // h)
    x0, x1 = np.arange(w) * W // w, -(-(np.arange(1, w + 1) * W) // w)
    t = c[:, y1][:, :, x1] - c[:, y0][:, :, x1] - c[:, y1][:, :, x0] + c[:, y0][:, :, x0]
    return (t / ((y1 - y0)[:, None] * (x1 - x0))).astype(np.float32)


class Net:
    """שלוש הרשתות של MTCNN, בחשבון ישיר בלי ספרייה כבדה."""
    def __init__(self):
        z = np.load(WEIGHTS)
        self.w = {k: z[k].astype(np.float32) for k in z.files}

    def _act(self, net, act, x):
        if not act:
            return x
        a = self.w["%s.%s.weight" % (net, act)].reshape((1, -1) + (1,) * (x.ndim - 2))
        return np.where(x > 0, x, x * a)

    def conv(self, net, name, act, x):
        w, k = self.w["%s.%s.weight" % (net, name)], self.w["%s.%s.weight" % (net, name)].shape[2]
        v = np.lib.stride_tricks.sliding_window_view(x, (k, k), axis=(2, 3))
        y = np.moveaxis(np.tensordot(v, w, ([1, 4, 5], [1, 2, 3])), 3, 1) + self.w["%s.%s.bias" % (net, name)][None, :, None, None]
        return self._act(net, act, y)

    def lin(self, net, name, act, x):
        return self._act(net, act, x @ self.w["%s.%s.weight" % (net, name)].T + self.w["%s.%s.bias" % (net, name)])

    def pnet(self, x):
        x = pool(self.conv("p", "conv1", "prelu1", x), 2)
        x = self.conv("p", "conv3", "prelu3", self.conv("p", "conv2", "prelu2", x))
        return self.conv("p", "conv4_2", None, x), soft(self.conv("p", "conv4_1", None, x))

    def rnet(self, x):
        x = pool(self.conv("r", "conv1", "prelu1", x), 3)
        x = pool(self.conv("r", "conv2", "prelu2", x), 3)
        x = self.conv("r", "conv3", "prelu3", x).transpose(0, 3, 2, 1).reshape(x.shape[0], -1)
        x = self.lin("r", "dense4", "prelu4", x)
        return self.lin("r", "dense5_2", None, x), soft(self.lin("r", "dense5_1", None, x))

    def onet(self, x):
        x = pool(self.conv("o", "conv1", "prelu1", x), 3)
        x = pool(self.conv("o", "conv2", "prelu2", x), 3)
        x = pool(self.conv("o", "conv3", "prelu3", x), 2)
        x = self.conv("o", "conv4", "prelu4", x).transpose(0, 3, 2, 1).reshape(x.shape[0], -1)
        x = self.lin("o", "dense5", "prelu5", x)
        return self.lin("o", "dense6_2", None, x), self.lin("o", "dense6_3", None, x), soft(self.lin("o", "dense6_1", None, x))

def nms(b, s, thr, mode="Union"):
    order, keep = np.argsort(-s), []
    area = (b[:, 2] - b[:, 0] + 1) * (b[:, 3] - b[:, 1] + 1)
    while len(order):
        i = order[0]
        keep.append(i)
        r = order[1:]
        w = np.maximum(0, np.minimum(b[i, 2], b[r, 2]) - np.maximum(b[i, 0], b[r, 0]) + 1)
        h = np.maximum(0, np.minimum(b[i, 3], b[r, 3]) - np.maximum(b[i, 1], b[r, 1]) + 1)
        inter = w * h
        o = inter / (np.minimum(area[i], area[r]) if mode == "Min" else area[i] + area[r] - inter)
        order = r[o <= thr]
    return np.array(keep, int)


def square(b):
    w, h = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
    m = np.maximum(w, h)
    x, y = b[:, 0] + w / 2 - m / 2, b[:, 1] + h / 2 - m / 2
    return np.stack([x, y, x + m, y + m], 1)


def crops(img, b, size):
    H, W = img.shape[1:]
    out, ok = [], []
    for k, (x0, y0, x1, y1) in enumerate(b.astype(int)):
        x0, y0, x1, y1 = max(0, x0 - 1), max(0, y0 - 1), min(W, x1), min(H, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        out.append(shrink(img[:, y0:y1, x0:x1], size, size))
        ok.append(k)
    return (np.stack(out) if out else None), ok


def detect(net, rgb, minsize=48, th=(0.6, 0.7, 0.75)):
    img = (rgb.astype(np.float32).transpose(2, 0, 1) - 127.5) * 0.0078125
    H, W = rgb.shape[:2]
    sc, B, S, R = 12.0 / minsize, [], [], []
    while min(H, W) * sc >= 12:
        reg, prob = net.pnet(shrink(img, int(H * sc + 1), int(W * sc + 1))[None])
        p, reg = prob[0, 1], reg[0]
        ys, xs = np.where(p >= th[0])
        if len(ys):
            b = np.stack([np.floor((2 * xs + 1) / sc), np.floor((2 * ys + 1) / sc), np.floor((2 * xs + 12) / sc), np.floor((2 * ys + 12) / sc)], 1)
            s = p[ys, xs]
            k = nms(b, s, 0.5)
            B.append(b[k]); S.append(s[k]); R.append(reg[:, ys, xs].T[k])
        sc *= 0.709
    if not B:
        return []
    b, s, r = np.concatenate(B), np.concatenate(S), np.concatenate(R)
    k = nms(b, s, 0.7)
    b, r = b[k], r[k]
    w, h = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
    b = square(np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1))
    x, ok = crops(img, b, 24)
    if x is None:
        return []
    b = b[ok]
    r, p = net.rnet(x)
    s = p[:, 1]
    m = s > th[1]
    b, s, r = b[m], s[m], r[m]
    if not len(b):
        return []
    k = nms(b, s, 0.7)
    b, r = b[k], r[k]
    w, h = b[:, 2] - b[:, 0] + 1, b[:, 3] - b[:, 1] + 1
    b = square(np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1))
    x, ok = crops(img, b, 48)
    if x is None:
        return []
    b = b[ok]
    r, pt, p = net.onet(x)
    s = p[:, 1]
    m = s > th[2]
    b, s, r, pt = b[m], s[m], r[m], pt[m]
    if not len(b):
        return []
    w, h = b[:, 2] - b[:, 0] + 1, b[:, 3] - b[:, 1] + 1
    pts = np.stack([w[:, None] * pt[:, :5] + b[:, :1] - 1, h[:, None] * pt[:, 5:10] + b[:, 1:2] - 1], 2)
    b = np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1)
    k = nms(b, s, 0.7, "Min")
    return [(b[i], float(s[i]), pts[i]) for i in k]
