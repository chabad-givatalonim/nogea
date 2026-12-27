# -*- coding: utf-8 -*-
"""מהפלט של הרשת (ear.py) למילים: חיפוש בכמה מסלולים במקביל, מה עוד יכול היה להיאמר בכל מקום, ובדיקה של נוסח מסוים מול הקול."""
import math
import re

import numpy as np

import lexicon
from hebrew import PREFIX, norm

NOT_A_WORD, RARE = 3.0, 0.15                    # כמה מפסיד מסלול עם מילה שלא קיימת בעברית, ועם מילה נדירה
MARKS = re.compile(r"[^\w\u05D0-\u05EA'\"]+")


class Heads:
    """המפענח: בכל רגע, מה הסימן הבא לפי הקול ולפי שני הסימנים האחרונים."""
    def __init__(self, W, vocab):
        self.tok = [str(t) for t in vocab]
        self.emb, self.conv = W["h.emb.w"], W["h.conv.w"].reshape(128, 4, 4, 2)
        self.pw, self.pb, self.ow, self.ob = W["h.pw.w"].T, W["h.pb"], W["h.ow.w"].T, W["h.ob"]
        self.start = [t.startswith("▁") for t in self.tok]
        self.text = [t.strip("▁") if i > 2 else "" for i, t in enumerate(self.tok)]
        self.key = ["▁" * s + norm(t) for s, t in zip(self.start, self.text)]          # הסימן כמו שהוא נספר במשפטים הרגילים: סוף מילה ואותיות בלבד
        self.free = [i for i, t in enumerate(self.tok) if i > 2 and re.fullmatch(r"[,.?!:;…\-–—]+", t)]          # פיסוק: לא משנה מה נאמר
        self.memo, self.first = {}, {}
        for i, t in enumerate(self.tok):
            if i > 2:
                self.first.setdefault(t[:1], []).append(i)

    def dec(self, ctx):
        r = self.memo.get(ctx)
        if r is None:
            a, b = ctx
            e = np.stack([self.emb[max(a, 0)] * (a >= 0), self.emb[b]], 1).reshape(128, 4, 2)
            r = self.memo[ctx] = np.maximum(np.einsum("gci,goci->go", e, self.conv).reshape(-1), 0) @ self.pw + self.pb
        return r

    def logp(self, enc, ctxs):
        """[מסלול, סימן]: הסתברות (לוג) של כל סימן ברגע הזה"""
        L = np.tanh(enc + np.stack([self.dec(c) for c in ctxs])) @ self.ow + self.ob
        L -= L.max(1, keepdims=True)
        return L - np.log(np.exp(L).sum(1, keepdims=True))


_rate = {}


def rate(word):
    """כמה סביר שהמילה קיימת: 0 = מילה נפוצה, שלילי = נדירה או לא קיימת."""
    r = _rate.get(word)
    if r is None:
        n, V = norm(word), lexicon.vocab()
        r = 0.0
        if V and len(n) >= 2 and re.search("[א-ת]", n) and not lexicon.mine(word):
            r = max([-RARE * (max(0.0, np.log2(max(1, V[b]) / 500.0)) + 0.7 * len(pre)) for pre, b in lexicon.splits(n) if b in V] or [-NOT_A_WORD])
            r = float(max(r, -NOT_A_WORD))
        _rate[word] = r
    return r


class Usual:
    """המשפטים שחוזרים בסרטונים ("תעקבו לעוד רעיונות מהפרשה"), כעץ של אותיות. מסלול שאומר אחד מהם מרוויח מעט על כל אות, ואם המשפט נשבר באמצע הרווח חוזר."""
    def __init__(self, rows):
        self.kids, self.worth, self.full, self.memo = [{}], [0.0], [False], {}
        for text, unit in rows:
            at = n = 0
            for c in "▁".join(norm(w) for w in text.split()):
                if c not in self.kids[at]:
                    self.kids[at][c] = len(self.kids)
                    self.kids.append({})
                    self.worth.append(0.0)
                    self.full.append(False)
                at, n = self.kids[at][c], n + (c != "▁")
                self.worth[at] = max(self.worth[at], unit * n)
            self.full[at] = True
        self.start = (False, 3, ())                            # לפני אות ראשונה של מילה? · כמה אותיות שימוש עוד יכולות לבוא לפני משפט · [(מקום בעץ, מה שכבר נזקף)]

    def step(self, st, text):
        """מה קורה כשנוספות האותיות האלה: (המצב החדש, כמה תלוי בהמשך, כמה נזקף עכשיו לתמיד)"""
        r = self.memo.get((st, text))
        if r is None:
            (fresh, root, act), keep = st, 0.0
            for c in text:
                if c == "▁":
                    if not fresh:
                        act = tuple((self.kids[n]["▁"], had) for n, had in act if "▁" in self.kids[n])
                        fresh, root = True, 3
                    continue
                new = {}
                for n, had in act + ((0, 0.0),) * (root > 0):
                    m = self.kids[n].get(c)
                    if m is not None:
                        new[m] = max(had, new.get(m, 0.0))
                fresh, root, act = False, root - 1 if root and c in PREFIX else 0, tuple(sorted(new.items()))
                gain = max((self.worth[m] - had for m, had in act if self.full[m]), default=0.0)
                if gain > 0:                                   # המשפט הושלם. אותן אותיות לא נזקפות שוב למשפט ארוך יותר
                    keep += gain
                    act = tuple((m, max(had, self.worth[m])) for m, had in act)
            r = self.memo[(st, text)] = ((fresh, root, act), max([self.worth[n] - had for n, had in act] + [0.0]), keep)
        return r


def search(H, E, usual=None, width=16, wide=10):
    """חיפוש בכמה מסלולים, עם נטייה קלה למשפטים הרגילים (Usual). מחזיר (הסימנים של המסלול הטוב [(סימן, פריים)], חלופות [(מילה, פריים ראשון, פריים אחרון, פער)])."""
    U = usual or Usual(())
    # הסימנים -> ציון, מתי כל סימן, המילה הפתוחה, מתי התחילה, המילה שלפניה, איפה במשפט רגיל, וכמה מהציון תלוי בהמשך שלו
    hyps, other = {(): (0.0, (), "", 0, None, U.start, 0.0)}, {}
    for t, e in enumerate(E):
        ctxs = [((-1, 0) + k[-2:])[-2:] for k in hyps]
        row = {c: i for i, c in enumerate(dict.fromkeys(ctxs))}
        P = H.logp(e, list(row))
        top, new = np.argpartition(-P, wide, axis=1)[:, :wide].tolist(), {}
        for c, (k, (sc, ts, w, at, last, st, up)) in zip(ctxs, hyps.items()):
            for y in top[row[c]]:
                lp = float(P[row[c], y])
                if lp < -8:
                    continue
                if y in (0, 2):
                    q, h = k, (sc + lp, ts, w, at, last, st, up)
                else:
                    go, hope, keep = U.step(st, H.key[y])
                    q, s = k + (y,), sc + lp + keep + hope - up
                    if H.start[y] or not k:
                        h = (s + (rate(w) if w else 0.0), ts + (t,), H.text[y], t, (w, at, ts[-1]) if w else last, go, hope)
                    else:
                        h = (s, ts + (t,), w + H.text[y], at, last, go, hope)
                o = new.get(q)
                if o:
                    a, b = (o, h) if o[0] >= h[0] else (h, o)
                    h = (a[0] + math.log1p(math.exp(b[0] - a[0])),) + a[1:]
                new[q] = h
        order = sorted(new, key=lambda k: -new[k][0])
        sure = sorted(new, key=lambda k: new[k][6] - new[k][0])          # מסלול שרק מקווה למשפט רגיל לא דוחק החוצה מסלול שנשמע טוב ממנו
        best = new[order[0]][0]
        hyps = {k: new[k] for k in dict.fromkeys(order[:width] + sure[:width]) if new[k][0] > best - 12}
        for h in hyps.values():                                # כל מילה שמסלול חי סיים, וכמה הוא רחוק מהטוב
            if h[4] and best - h[0] < other.get(h[4], 99):
                other[h[4]] = best - h[0]
    end = max(hyps, key=lambda k: hyps[k][0] - hyps[k][6] + (rate(hyps[k][2]) if hyps[k][2] else 0.0))
    for h in hyps.values():
        if h[2]:
            q = (h[2], h[3], h[1][-1])
            other[q] = min(other.get(q, 99), max(0.0, hyps[end][0] - hyps[end][6] - h[0] + h[6]))
    return list(zip(end, hyps[end][1])), [(w, a, b, g) for (w, a, b), g in other.items()]


def words_of(H, seq):
    """[(המילה, פריים ראשון, פריים אחרון, סימן ראשון, סימן אחרון)]. פיסוק שיצא לבדו שייך למילה שלפניו."""
    out = []
    for i, (y, t) in enumerate(seq):
        if out and (not H.start[y] or not norm(H.text[y]) and not (i + 1 < len(seq) and not H.start[seq[i + 1][0]])):
            out[-1][0] += H.text[y]
            out[-1][4] = i
            if norm(H.text[y]):
                out[-1][2] = t
        else:
            out.append([H.text[y], t, t, i, i])
    return [w for w in out if norm(w[0])]


def options(words, k, other, most=3):
    """מה עוד נשמע באותו מקום ממש: [(פער, מילה)], הקרובה קודם."""
    w, a, b = words[k][:3]
    skip = {norm(words[j][0]) for j in range(max(0, k - 3), min(len(words), k + 4))}
    out = {}
    for v, x, y, g in other:
        n = norm(v)
        if n and n not in skip and (abs(x - a) <= 4 and abs(y - b) <= 8 or abs(y - b) <= 3 and abs(x - a) <= 8) and g < out.get(n, (99,))[0]:
            out[n] = (g, v)
    return sorted(out.values())[:most]


def spoken(text):
    """הנוסח כפי שהוא נשמע: בלי פיסוק."""
    return " ".join(w for w in MARKS.sub(" ", text.replace("״", '"').replace("׳", "'")).split() if norm(w))


def silence(H, E, ctx=(-1, 0)):
    """כמה מתאים לקול שלא נאמר בו כלום."""
    return float(sum(np.logaddexp(p[0], p[2]) for p in (H.logp(e, [ctx])[0] for e in E)))


def compare(npz, a, b, texts):
    """כמה כל נוסח מתאים לקטע הקול שבין a ל-b (בשניות). 0 = בדיוק מה שנשמע."""
    z = np.load(npz)
    H, at = Heads({k: z[k].astype(np.float32) for k in z.files if k.startswith("h.")}, z["vocab"]), z["at"]
    n = max(0, int(np.searchsorted(at, a + 0.1, "right")) - 1)
    E, seq = z["E%d" % n].astype(np.float32), z["S%d" % n]
    f0 = int(max(0, (a - 0.12 - at[n]) * 25))
    f1 = min([int(t) for y, t in seq if t > (b + 0.2 - at[n]) * 25 and H.tok[y].startswith("▁")] + [len(E)])          # עד המילה הבאה: סוף המילה נכתב לפעמים חצי שנייה אחרי הקול
    ctx = tuple(([-1, 0] + [int(y) for y, t in seq if t < f0])[-2:])
    return [fits(H, E[f0:f1], t, ctx) for t in texts]


def fits(H, E, text, ctx=(-1, 0), width=20):
    """כמה הנוסח הזה מתאים לקול (לוג הסתברות). כל חלוקה של הנוסח לסימנים נחשבת, והפיסוק חופשי."""
    want = "".join("▁" + w for w in spoken(text).split())
    if not want:
        return -1e3
    hyps = {(*ctx, 0): 0.0}                                   # (שני סימנים אחרונים, כמה תווים כבר נאמרו)
    for t in range(len(E)):
        ks = list(hyps)
        P, new = H.logp(E[t], [k[:2] for k in ks]), {}

        def put(k, q):
            new[k] = float(np.logaddexp(new[k], q)) if k in new else q
        for i, (a, b, at) in enumerate(ks):
            sc = hyps[ks[i]]
            put((a, b, at), sc + float(np.logaddexp(P[i, 0], P[i, 2])))
            for go in (at, at + 1) if want[at:at + 1] == '"' else (at,):          # גרשיים ("חז"ל"): לא תמיד נכתבים
                for y in H.first.get(want[go:go + 1], ()):
                    s = H.tok[y]
                    if P[i, y] > -14 and want.startswith(s, go):
                        put((b, y, go + len(s)), sc + float(P[i, y]))
            if at == len(want) or want[at] == "▁":
                for y in H.free:
                    if P[i, y] > -9:
                        put((b, y, at), sc + float(P[i, y]))
        order, seen, hyps = sorted(new.items(), key=lambda q: -q[1]), {}, {}
        top = order[0][1]
        for k, v in order:                                    # לכל אורך שכבר נאמר נשארים שני מסלולים, כדי שלא יאבדו מסלולים שרק מאחרים מעט
            n = seen.get(k[2], 0)
            if v > top - 25 and n < 2 and len(hyps) < width:
                hyps[k], seen[k[2]] = v, n + 1
    done = [v for k, v in hyps.items() if k[2] == len(want)]
    return float(np.logaddexp.reduce(done)) if done else -1e3
