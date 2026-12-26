# -*- coding: utf-8 -*-
"""איתור קטעי דיבור מדויק לפי עוצמת הקול (רזולוציה של 10 מילישניות)."""
import numpy as np

HOP = 0.01


def envelope(x, sr):
    """עוצמה ב-dB לכל 10ms, עם דגש על תחום הדיבור."""
    hop = int(sr * HOP)
    n = len(x) // hop
    if n == 0:
        return np.zeros(0, np.float32)
    # הדגשת תדרים גבוהים קלה: עיצורים חלשים (ס, ש, ת, פ) נספרים כדיבור ולא נחתכים
    y = np.append(x[:1], x[1:] - 0.55 * x[:-1])
    f = y[: n * hop].reshape(n, hop)
    db = 20 * np.log10(np.sqrt((f * f).mean(1)) + 1e-7)
    pad = np.pad(db, 1, mode="edge")
    return ((pad[:-2] + pad[1:-1] + pad[2:]) / 3).astype(np.float32)


def threshold(env):
    if len(env) == 0:
        return -50.0
    floor = float(np.percentile(env, 15))
    top = float(np.percentile(env, 95))
    if top - floor < 12:           # כמעט אין שקט בצילום
        return floor + 4
    return float(np.clip(floor + 0.36 * (top - floor), top - 36, top - 14))


def islands(env, thr=None, min_gap=0.22, min_len=0.05):
    """רצפי דיבור [התחלה, סוף, שיא]. הפסקה קצרה מ-min_gap לא מפצלת."""
    if thr is None:
        thr = threshold(env)
    act = env > thr
    out = []
    n, i = len(act), 0
    gap = int(round(min_gap / HOP))
    while i < n:
        if not act[i]:
            i += 1
            continue
        j = i
        last = i
        while j < n and j - last <= gap:
            if act[j]:
                last = j
            j += 1
        s, e = i, last + 1
        if (e - s) * HOP >= min_len:
            out.append([round(s * HOP, 3), round(e * HOP, 3), float(env[s:e].max())])
        i = max(j, last + 1)
    # הרחבה עדינה לזנב/התחלה חלשים (עד 60ms) כל עוד עדיין מעל רצפת הרעש
    low = thr - 7
    for k, isl in enumerate(out):
        s, e = int(round(isl[0] / HOP)), int(round(isl[1] / HOP))
        lim_s = int(round(out[k - 1][1] / HOP)) + 3 if k else 0
        lim_e = int(round(out[k + 1][0] / HOP)) - 3 if k + 1 < len(out) else n
        c = 0
        while s > lim_s and c < 6 and env[s - 1] > low:
            s -= 1
            c += 1
        c = 0
        while e < lim_e and c < 8 and env[e] > low:
            e += 1
            c += 1
        isl[0], isl[1] = round(s * HOP, 3), round(e * HOP, 3)
    return out


def quietest(env, t0, t1):
    """הנקודה השקטה ביותר בין שתי מילים – המקום הבטוח לחיתוך."""
    a = max(0, int(round(t0 / HOP)))
    b = min(len(env), int(round(t1 / HOP)) + 1)
    if b - a < 1:
        return round((t0 + t1) / 2, 3)
    k = a + int(np.argmin(env[a:b]))
    return round((k + 0.5) * HOP, 3)
