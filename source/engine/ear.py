# -*- coding: utf-8 -*-
"""תמלול עברי שלם ב-numpy בלבד: קובץ אחד של כ-25MB, בלי ספריות נוספות ובלי אינטרנט.

המודל: ivrit-ai/zipformer2-66m-streaming-he (CC-BY-4.0), מכווץ לכ-3 ביטים למשקולת. כאן הוא רץ על מקטע שלם,
כך שכל רגע רואה גם את מה שנאמר אחריו, ולא רק שנייה קדימה כמו בתמלול חי."""
import json
import lzma
import struct
from functools import lru_cache

import numpy as np

SR = 16000
LAYERS, DIMS, HEADS = (2, 2, 3, 4, 3, 2), (192, 256, 384, 512, 384, 256), (4, 4, 4, 8, 4, 4)
KERN, DOWN = (31, 31, 15, 15, 15, 31), (1, 2, 4, 8, 4, 2)
QD, PD, POS = 32, 4, 48
HEAD, TAIL = 0.32, 0.5                          # שקט לפני המקטע ואחריו, כדי שהמילה האחרונה תצא עד הסוף
STEP = 0.04                                     # הרשת מוציאה 25 פריימים בשנייה


# ---------- קריאת הקובץ ----------
def _symbols(H, freq, state, words):
    """פענוח rANS: אלפי מסלולים במקביל, סמל אחד מכל מסלול בכל צעד."""
    n, L, bits, K, S = H["n"], H["lanes"], H["bits"], H["classes"], 2 * H["top"] + 1
    M = 1 << bits
    f = freq.reshape(K, S).astype(np.uint32)
    sym = np.concatenate([np.repeat(np.arange(S), f[k]) for k in range(K)]).astype(np.uint8)          # [מחלקה, מקום] -> סמל
    base = np.concatenate([np.zeros((K, 1), np.uint32), np.cumsum(f, 1)[:, :-1]], 1).astype(np.uint32)
    k = np.repeat(np.arange(K), M)
    F, B = f[k, sym], np.tile(np.arange(M, dtype=np.uint32), K) - base[k, sym]
    return sym, F.astype(np.uint32), B.astype(np.uint32), state.astype(np.uint32), words, L, bits, n


def load(path):
    """קובץ אחד -> כל המשקולות. מחזיר (משקולות, רשימת הסימנים)."""
    raw = memoryview(open(path, "rb").read())
    if bytes(raw[:4]) != b"EAR1":
        raise ValueError("קובץ התמלול פגום")
    size = struct.unpack("<I", raw[4:8])[0]
    H, at, blobs = json.loads(lzma.decompress(raw[8:8 + size])), 8 + size, []
    for b in H["blobs"]:
        blobs.append(raw[at:at + b])
        at += b
    if at != len(raw):
        raise ValueError("קובץ התמלול לא שלם")
    ints, freq, far, small = (lzma.decompress(b) for b in blobs[:4])
    sym, F, B, x, words, L, bits, n = _symbols(H, np.frombuffer(freq, np.uint16), np.frombuffer(blobs[4], np.uint32), np.frombuffer(blobs[5], np.uint16))
    rows, cols = sum(m[1] for m in H["mats"]), sum(m[2] for m in H["mats"])
    q = np.frombuffer(ints, np.int8).astype(np.int32)
    r, c, a, b = q[:rows], q[rows:rows + cols], q[rows + cols:2 * rows + cols], q[2 * rows + cols:]
    cls = np.zeros(-(-n // L) * L, np.uint32)
    i = j = at = 0
    for _, h, w, _, _ in H["mats"]:
        cls[at:at + h * w] = np.clip(a[i:i + h, None] + b[None, j:j + w] + H["zero"], 0, H["classes"] - 1).reshape(-1)
        i, j, at = i + h, j + w, at + h * w
    cls <<= bits
    out, pos, mask, low = np.empty(len(cls), np.uint8), 0, np.uint32((1 << bits) - 1), np.uint32(1 << 16)
    x, shift = x.copy(), np.uint32(bits)
    for t in range(0, len(cls), L):
        k = cls[t:t + L] + (x & mask)
        out[t:t + L] = sym[k]
        x = F[k] * (x >> shift) + B[k]
        need = np.flatnonzero(x < low)
        x[need] = (x[need] << np.uint32(16)) | words[pos:pos + len(need)]
        pos += len(need)
    del cls
    extra = {}
    idx, val = np.frombuffer(far[:4 * H["far"]], np.uint32), np.frombuffer(far[4 * H["far"]:], np.int16)
    for p, v in zip(idx.tolist(), val.tolist()):
        extra[p] = v
    W, i, j, at, order = {}, 0, 0, 0, sorted(extra)
    for name, h, w, d, kind in H["mats"]:                 # kind: 0 = מטריצה גדולה, 1 = המפענח, 2 = גרעין של קונבולוציה
        m = out[at:at + h * w].astype(np.float32) - H["top"]
        while order and order[0] < at + h * w:
            p = order.pop(0)
            m[p - at] = extra[p]
        m = m.reshape(h, w) * ((1.0 if kind else H["D"]) * 2.0 ** (d / 6)) * (2.0 ** (-r[i:i + h, None] / 6)).astype(np.float32) * (2.0 ** (-c[None, j:j + w] / 6)).astype(np.float32)
        W[name if kind == 2 else name + ".w"] = m.astype(np.float32)
        i, j, at = i + h, j + w, at + h * w
    v, at = np.frombuffer(small, np.float16).astype(np.float32), 0
    for name, shape in H["small"]:
        n = int(np.prod(shape))
        W[name] = v[at:at + n].reshape(shape)
        at += n
    return W, H["vocab"]


# ---------- הקול כתמונה של תדרים (כמו kaldi) ----------
@lru_cache(maxsize=1)
def _banks(n=80, nfft=512, low=20.0, high=SR / 2 - 400.0):
    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f, np.float64) / 700.0)
    lo, d = mel(low), (mel(high) - mel(low)) / (n + 1)
    m, k = mel(SR / nfft * np.arange(nfft // 2)), np.arange(n)[:, None]
    w = np.maximum(0.0, np.minimum((m - lo) / d - k, k + 2 - (m - lo) / d))
    win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    return np.pad(w, ((0, 0), (0, 1))).astype(np.float32).T, win.astype(np.float32)


def fbank(x):
    """דגימות בין 1- ל-1, 16kHz -> [פריימים של 10ms, 80]"""
    B, win = _banks()
    x = np.asarray(x, np.float32)
    n, L = (len(x) + 80) // 160, len(x)
    idx = 160 * np.arange(n)[:, None] + 80 - 200 + np.arange(400)
    idx = np.where(idx < 0, -idx - 1, idx)
    idx = np.clip(np.where(idx >= L, 2 * L - 1 - idx, idx), 0, L - 1)
    out = np.empty((n, 80), np.float32)
    for a in range(0, n, 1000):
        f = x[idx[a:a + 1000]]
        f = f - f.mean(1, keepdims=True)
        f = np.concatenate([f[:, :1] * 0.03, f[:, 1:] - 0.97 * f[:, :-1]], 1) * win
        p = np.fft.rfft(f, 512)
        p = (p.real ** 2 + p.imag ** 2).astype(np.float32)
        out[a:a + 1000] = np.log(np.maximum(p @ B, 1.1920929e-07))
    return out


# ---------- הרשת ----------
def _soft(x, shift, minus):
    """log(1 + exp(x - shift)) - 0.08 x - minus, במקום ובלי מערכים מיותרים"""
    y = np.minimum(x - np.float32(shift), np.float32(40.0))
    np.exp(y, out=y)
    y += np.float32(1.0)
    np.log(y, out=y)
    x = x * np.float32(0.08)
    x += np.float32(minus)
    y -= x
    return y


def swl(x):
    return _soft(x, 4.0, 0.035)


def swr(x):
    return _soft(x, 1.0, 0.313261687)


def positions(T):
    x = np.arange(-(T - 1), T, dtype=np.float32)[:, None]
    c = POS ** 0.5
    y = np.arctan(c * np.sign(x) * (np.log(np.abs(x) + c) - np.log(c)) / (POS / (2 * np.pi)))
    f = y * (1 + np.arange(POS // 2, dtype=np.float32))
    pe = np.empty((2 * T - 1, POS), np.float32)
    pe[:, 0::2], pe[:, 1::2] = np.cos(f), np.sin(f)
    pe[:, -1] = 1.0
    return pe


def conv2(x, w, b, stride):
    """[ערוצים, זמן, תדר]"""
    v = np.lib.stride_tricks.sliding_window_view(x, w.shape[2:], axis=(1, 2))[:, ::stride[0], ::stride[1]]
    C, T, F = v.shape[:3]
    y = v.transpose(1, 2, 0, 3, 4).reshape(T * F, -1) @ w.reshape(w.shape[0], -1).T + b
    return y.reshape(T, F, -1).transpose(2, 0, 1)


def deep(x, w):
    """קונבולוציה נפרדת לכל ערוץ: [זמן + k - 1, ערוצים] עם [ערוצים, k]. בגושים קטנים, כדי שהכול יישאר בזיכרון המהיר."""
    k, n = w.shape[1], len(x) - w.shape[1] + 1
    out, B = np.empty((n, x.shape[1]), np.float32), 48
    t = np.empty((B, x.shape[1]), np.float32)
    for a in range(0, n, B):
        b = min(n, a + B)
        y, q = out[a:b], t[:b - a]
        np.multiply(x[a:b], w[:, 0], out=y)
        for i in range(1, k):
            np.multiply(x[a + i:b + i], w[:, i], out=q)
            y += q
    return out


class Net:
    def __init__(self, W):
        self.W = W

    def lin(self, name, x):
        y, b = x @ self.W[name + ".w"], self.W.get(name + ".b")
        if b is not None:
            y += b
        return y

    def norm(self, name, x):
        d = x - self.W[name + ".bias"]
        return x * (np.einsum("ij,ij->i", d, d)[:, None] / np.float32(x.shape[1])) ** np.float32(-0.5) * np.exp(self.W[name + ".scale"])

    def front(self, f):
        """[פריימים של 10ms, 80] -> [פריימים של 20ms, 192]"""
        W = self.W
        x = np.pad(f[None], ((0, 0), (0, 0), (1, 1)))
        x = swr(conv2(x, W["e.c0.w"], W["e.c0.b"], (1, 1)))
        x = swr(conv2(x, W["e.c4.w"], W["e.c4.b"], (2, 2)))
        x = swr(conv2(x, W["e.c7.w"], W["e.c7.b"], (1, 2)))
        C, T, F = x.shape
        p, w = np.pad(x, ((0, 0), (3, 3), (3, 3))), W["e.dw.w"][:, 0]
        y = np.zeros_like(x)
        for i in range(7):
            for j in range(7):
                y += p[:, i:i + T, j:j + F] * w[:, i, j][:, None, None]
        y = (y + W["e.dw.b"][:, None, None]).reshape(C, -1).T
        x = x + self.lin("e.pw2", swl(self.lin("e.pw1", y))).T.reshape(C, T, F)
        return self.norm("e.norm", self.lin("e.out", x.transpose(1, 0, 2).reshape(T, -1)))

    def attention(self, n, x, H, pe):
        T, q = len(x), self.lin(n + ".att", x)
        k = q[:, H * QD:2 * H * QD].reshape(T, H, QD).transpose(1, 2, 0)
        p = q[:, 2 * H * QD:].reshape(T, H, PD)
        s = q[:, :H * QD].reshape(T, H, QD).transpose(1, 0, 2) @ k
        e = (pe @ self.W[n + ".pos.w"]).reshape(2 * T - 1, H, PD)
        for h in range(H):                                                 # המרחק בין כל שני רגעים: אלכסון אחרי אלכסון
            r = p[:, h] @ e[:, h].T                                        # [זמן, מרחק]
            v = np.lib.stride_tricks.as_strided(r[:, T - 1:], (T, T), (r.strides[0] - r.strides[1], r.strides[1]))
            s[h] += v
        s -= s.max(-1, keepdims=True)
        np.exp(s, out=s)
        s /= s.sum(-1, keepdims=True)
        return s

    def glu(self, n, x, K):
        W, y = self.W, self.lin(n + ".in", x)
        T, D, h = len(x), y.shape[1] // 2, K // 2
        g = np.negative(y[:, D:])
        np.exp(np.minimum(g, 40.0, out=g), out=g)
        g += 1.0
        y = np.pad(y[:, :D] / g, ((h, h), (0, 0)))
        z = deep(y[:len(y) - h], W[n + ".cw"])
        z += W[n + ".cb"]
        u = deep(y, W[n + ".kw"])
        u += W[n + ".kb"]
        L, R = W[n + ".L"], W[n + ".R"]
        m = min(T, L.shape[1])
        s = np.ones((T, D), np.float32)
        s[:m] += L[:, :m].T
        s[T - m:] += R[:, R.shape[1] - m:].T
        u *= s
        z += u
        return self.lin(n + ".out", swr(z))

    @staticmethod
    def mix(a, x):
        """[ראשים, זמן, זמן] על [זמן, ראשים * d]"""
        T, H = len(x), len(a)
        return (a @ x.reshape(T, H, -1).transpose(1, 0, 2)).transpose(1, 0, 2).reshape(T, -1)

    def layer(self, n, x, H, K, pe):
        W, x0 = self.W, x
        a = self.attention(n, x, H, pe)

        def ff(k, v):
            return self.lin("%s.f%d.out" % (n, k), swl(self.lin("%s.f%d.in" % (n, k), v)))
        x = x + ff(1, x)
        s, v, g = np.split(self.lin(n + ".na.in", x), 3, 1)
        x += self.lin(n + ".na.out", self.mix(a[:1], v * np.tanh(s)) * g)
        x += self.lin(n + ".s1.out", self.mix(a, self.lin(n + ".s1.in", x)))
        x += self.glu(n + ".c1", x, K)
        x += ff(2, x)
        x = x0 + (x - x0) * W[n + ".mid"]
        x += self.lin(n + ".s2.out", self.mix(a, self.lin(n + ".s2.in", x)))
        x += self.glu(n + ".c2", x, K)
        x += ff(3, x)
        return x0 + (self.norm(n + ".norm", x) - x0) * W[n + ".by"]

    @staticmethod
    def shrink(x, w):
        d = len(w)
        x = np.pad(x, ((0, -len(x) % d), (0, 0)), mode="edge")
        return np.einsum("tdc,d->tc", x.reshape(len(x) // d, d, -1), w)

    def run(self, f):
        """[פריימים של 10ms, 80] -> [פריימים של 40ms, 512]"""
        W, x, outs, pes = self.W, self.front(f.astype(np.float32)), [], {}
        for i, (L, D, H, K, d) in enumerate(zip(LAYERS, DIMS, HEADS, KERN, DOWN)):
            x = x[:, :D] if x.shape[1] >= D else np.pad(x, ((0, 0), (0, D - x.shape[1])))
            y = self.shrink(x, W["%d.down" % i]) if d > 1 else x
            pe = pes.setdefault(len(y), None)
            if pe is None:
                pe = pes[len(y)] = positions(len(y))
            for j in range(L):
                y = self.layer("%d.%d" % (i, j), y, H, K, pe)
            if d > 1:
                y = x + (np.repeat(y, d, 0)[:len(x)] - x) * W["%d.comb" % i]
            x = y
            outs.append(x)
        y, cur = [outs[-1]], DIMS[-1]
        for i in range(len(DIMS) - 2, -1, -1):
            if DIMS[i] > cur:
                y.append(outs[i][:, cur:DIMS[i]])
                cur = DIMS[i]
        return self.lin("proj", self.shrink(np.concatenate(y, 1), W["down"]))
