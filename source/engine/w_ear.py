# -*- coding: utf-8 -*-
"""תמלול בלי להוריד כלום: המודל הקטן שמגיע עם הסקיל (assets/ear.bin), ב-numpy בלבד.
כותב asr.json באותו מבנה של w_asr, ולכן כל מה שאחריו לא משתנה. שימוש: w_ear.py <work_dir>"""
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")              # מקטע לכל ליבה, ולא כמה ליבות על אותו מקטע
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import ear
import hear
import lexicon
import speech
from common import KIT, cores, read_json, write_json
from hebrew import norm
from media import resample16

SR, STEP = ear.SR, ear.STEP
FIX_LEAD, FIX_GAP, NEAR_GAP = 3.0, 2.0, 4.5     # מילה לא קיימת: מתי ההצעה נכנסת לבד, ומתי היא רק מוצעת
DOUBT = 3.5                                     # פער קטן מזה בין המילה לחלופה: המקום מסומן לבדיקה


def say(stage, value):
    print("P %s %.3f" % (stage, value), flush=True)


def windows(x, top=18.0, low=9.0):
    """מקטעים של עד 18 שניות, שנחתכים ברגע השקט ביותר."""
    h = SR // 100
    n = len(x) // h
    if not n:
        return [(0, len(x))]
    e = np.convolve(np.log(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1) + 1e-12) + 1e-5), np.ones(25) / 25, "same")
    out, a = [], 0
    while n - a > top * 100:
        lo, hi = a + int(low * 100), a + int(top * 100)
        b = lo + int(e[lo:hi].argmin())
        out.append((a * h, b * h))
        a = b
    return out + [(a * h, len(x))]


def settle(words, islands):
    """לאיזה קטע דיבור שייכת כל מילה. הסדר נשמר, ומילה לא נשארת בתוך שקט: מחפשים את החלוקה עם הכי מעט חריגה.
    קטע שנשאר בלי מילים נחשב רעש ויורד מהסרטון, ולכן קטע ארוך נשאר ריק רק אם אין שום מילה קרובה.
    הרשת רואה גם את ההמשך, ולפעמים כותבת מילה עוד לפני שנאמרה: מילה שנפלה בשקט שייכת בדרך כלל לקטע שאחריו."""
    n, m = len(words), len(islands)
    out = [[] for _ in islands]
    if not n or not m:
        return out
    s, e = (np.array([i[q] for i in islands]) for q in (0, 1))
    a, b = (np.array([w[q] for w in words]) for q in "ab")
    miss = 0.5 * np.maximum(0, s[None] - a[:, None]) + 1.5 * np.maximum(0, b[:, None] - e[None])
    empty = 0.25 * np.minimum(1.0, (e - s) / 0.3)
    best = np.full((m + 1, n + 1), np.inf)
    back = np.zeros((m + 1, n + 1), int)
    best[0, 0] = 0
    for k in range(m):
        c = np.concatenate([[0], np.cumsum(miss[:, k])])
        for j in range(n + 1):                                # הקטע k מקבל את המילים i..j
            i0 = max(0, j - 160)
            v = best[k, i0:j + 1] + (c[j] - c[i0:j + 1])
            v[-1] += empty[k]
            q = int(v.argmin())
            best[k + 1, j], back[k + 1, j] = v[q], i0 + q
    j = n
    for k in range(m, 0, -1):
        i = back[k, j]
        out[k - 1] = words[i:j]
        j = i
    return out


def noise(H, L, runs, env):
    """המודל שומע לפעמים "תודה רבה" ברעש של הטלפון. מילים שיצאו מרגע שאין בו עוצמה של דיבור, ושקט מתאים לו כמעט כמותן, יורדות."""
    thr, out, i = speech.threshold(env), [], 0
    while i < len(L):
        j = i
        while j + 1 < len(L) and L[j + 1]["r"] == L[i]["r"] and L[j + 1]["a"] - L[j]["b"] < 0.6:
            j += 1
        g = L[i:j + 1]
        lv = env[int(max(0, g[0]["a"] - 0.1) * 100): int((g[-1]["b"] + 0.1) * 100) + 1]
        E, seq = runs[g[0]["r"]]
        if len(lv) and np.percentile(lv, 90) < thr:
            f0 = seq[g[0]["i"] - 1][1] + 1 if g[0]["i"] else 0
            f1 = seq[g[-1]["j"] + 1][1] if g[-1]["j"] + 1 < len(seq) else len(E)
            ctx = tuple(([-1, 0] + [y for y, _ in seq[:g[0]["i"]]])[-2:])
            if hear.fits(H, E[f0:f1], " ".join(w["t"] for w in g), ctx) - hear.silence(H, E[f0:f1], ctx) < 4:
                g = []
        out += g
        i = j + 1
    return out


def edges(H, home, islands, alone):
    """מילה אחרונה של קטע שנדחסה לזמן קצר מכדי להיאמר: אולי היא בכלל הראשונה של הקטע הבא. מקשיבים לשני הקטעים לחוד ומחליטים."""
    for k in range(len(home) - 1):
        A, B = home[k], home[k + 1]
        for n in (1, 2):
            tail = A[-n:]
            if len(A) <= n or not B or tail[-1]["b"] - tail[0]["a"] >= 0.04 * sum(len(norm(w["t"])) for w in tail):
                continue
            ta, tb, tt = (" ".join(w["t"] for w in q) for q in (A[:-n], B, tail))
            stay = hear.fits(H, alone(k), ta + " " + tt) + hear.fits(H, alone(k + 1), tb)
            move = hear.fits(H, alone(k), ta) + hear.fits(H, alone(k + 1), tt + " " + tb)
            if move > stay:
                home[k], home[k + 1] = A[:-n], tail + B
                break
    return home


def look_again(H, L, runs):
    """מילה שלא קיימת בעברית: אילו מילים אמיתיות דומות מתאימות לאותו רגע בקול. אותם סימונים כמו ב-w_asr:
    near = הצעות, fix = ההצעה הראשונה בטוחה מספיק להיכנס לבד, sure = נשמעה נכון ופשוט נדירה."""
    said = [lexicon.family([w["t"]]) for w in L]
    odd = [k for k, w in enumerate(L) if not lexicon.known(w["t"])][:14]
    for q, k in enumerate(odd):
        say("look", q / len(odd))
        w, (E, seq) = L[k], runs[L[k]["r"]]
        cand = lexicon.alike(w["t"], 24)
        w["p"] = min(w["p"], 0.6)
        if not cand:
            continue
        topic = set().union(*(s for i, s in enumerate(said) if i != k))
        after = L[k + 1] if k + 1 < len(L) and L[k + 1]["r"] == w["r"] else None
        f0 = seq[w["i"] - 1][1] + 1 if w["i"] else 0
        j = (after or w)["j"] + 1
        f1 = seq[j][1] if j < len(seq) else len(E)
        ctx = tuple(([-1, 0] + [y for y, _ in seq[:w["i"]]])[-2:])
        tail = " " + after["t"] if after else ""

        def score(t):
            return hear.fits(H, E[f0:f1], t + tail, ctx)
        me = score(w["t"])
        rank = sorted(((score(lexicon.dress(w["t"], c)) + (lexicon.stem(c) in topic), c) for c, _ in cand), reverse=True)
        top, word = rank[0]
        lead = top - rank[1][0] if len(rank) > 1 else 9.0
        if lexicon.respelled(w["t"], word) and top > me - 2:
            w["t"] = lexicon.dress(w["t"], word)
            w.pop("alt", None)
        elif top > me - NEAR_GAP and not lexicon.kin(w["t"], word):
            w["near"] = [lexicon.spell(c) for s, c in rank[:2] if s > top - 3]
            if lead >= FIX_LEAD and top > me - FIX_GAP:
                w["fix"] = 1
        elif top < me - NEAR_GAP:
            w["sure"] = 1


def main():
    work = Path(sys.argv[1])
    say("load", 0)
    t0 = time.time()
    W, vocab = ear.load(KIT / "ear.bin")
    net, H, usual = ear.Net(W), hear.Heads(W, vocab), hear.Usual(lexicon.usual())
    x = resample16(work / "voice_raw.wav")
    islands = [i[:2] for i in read_json(work / "islands.json")["islands"]]
    cut, done = windows(x), []
    total = sum(b - a for a, b in cut)

    def sound(a, b):
        return net.run(ear.fbank(np.concatenate([np.zeros(int(ear.HEAD * SR), np.float32), x[a:b], np.zeros(int(ear.TAIL * SR), np.float32)])))

    def listen(c):
        E = sound(*c)
        a, b = c
        r = hear.search(H, E, usual)
        done.append(b - a)
        say("full", sum(done) / total)
        return E, r
    t1 = time.time()
    with ThreadPoolExecutor(cores()) as pool:
        got = dict(zip(sorted(cut, key=lambda c: c[0] - c[1]), pool.map(listen, sorted(cut, key=lambda c: c[0] - c[1]))))
    runs, L = [], []
    for c in cut:
        E, (seq, other) = got[c]
        zero, ws = c[0] / SR - ear.HEAD, hear.words_of(H, seq)
        for k, (t, f0, f1, i, j) in enumerate(ws):
            near = hear.options(ws, k, other)
            g = near[0][0] if near else 9.0
            w = {"t": t, "a": zero + f0 * STEP - late(W["t.start"], E, f0), "b": zero + f1 * STEP - late(W["t.end"], E, f1),
                 "p": round(min(0.96, 0.55 + 0.08 * g), 3) if g < DOUBT else 0.94 if near else 0.96, "r": len(runs), "i": i, "j": j}
            if g < DOUBT:
                w["alt"] = near[0][1]
                w["more"] = [v for _, v in near[1:]]
            L.append(w)
        runs.append((E, seq))
    for k, w in enumerate(L):                                 # זמנים עולים, ובתוך ההקלטה
        w["a"] = max(0.0, w["a"], L[k - 1]["a"] + 0.04 if k else 0.0)
        w["b"] = max(w["b"], w["a"] + 0.06)
    for k in range(len(L) - 1):
        if L[k]["b"] > L[k + 1]["a"]:
            m = (L[k]["b"] + L[k + 1]["a"]) / 2
            L[k]["b"], L[k + 1]["a"] = max(L[k]["a"] + 0.03, m), max(L[k]["a"] + 0.03, m)
    t2 = time.time()
    try:
        look_again(H, L, runs)
    except Exception as e:  # noqa: BLE001 – הצעות לתיקון הן תוספת, לא תנאי
        print("W second look", repr(e), file=sys.stderr)
    env = np.load(work / "env.npy")
    L, kept = noise(H, L, runs, env), {}

    def alone(k):
        if k not in kept:
            s, e = islands[k]
            s = max(0.0, s - 0.15, (islands[k - 1][1] + s) / 2 if k else 0.0)
            e = min(len(x) / SR, e + 0.22, (e + islands[k + 1][0]) / 2 if k + 1 < len(islands) else 1e9)
            kept[k] = sound(int(s * SR), int(e * SR))
        return kept[k]
    home = edges(H, settle(L, islands), islands, alone)
    # מה שהרשת שמעה נשמר, כדי שאפשר יהיה לבדוק נוסח אחר מול הקול (chat.py hear) בלי להקשיב שוב מהתחלה
    np.savez(work / "ear.npz", vocab=np.array(vocab), at=np.array([c[0] / SR - ear.HEAD for c in cut]), **{"E%d" % k: E.astype(np.float16) for k, (E, _) in enumerate(runs)},
             **{"S%d" % k: np.array(s, np.int32).reshape(-1, 2) for k, (_, s) in enumerate(runs)}, **{k: v.astype(np.float16) for k, v in W.items() if k.startswith("h.")})

    def clean(w):
        return {k: round(float(v), 3) if k in "ab" else v for k, v in w.items() if k not in ("more", "r", "i", "j")}
    write_json(work / "asr.json", {
        "by": "ear", "full": [dict(clean(w), more=w.get("more") or [], r=w["r"], i=w["i"], j=w["j"]) for w in L],
        "islands": [{"s": s, "e": e, "words": [clean(w) for w in ws]} for (s, e), ws in zip(islands, home)],
        "took": [round(t1 - t0, 1), round(t2 - t1, 1), round(time.time() - t2, 1)]})
    say("done", 1)


def late(w, E, f):
    """בכמה הרשת מאחרת לכתוב את המילה אחרי שנאמרה."""
    return float(np.concatenate([E[max(0, f - 3)], E[f]]) @ w[:-1] + w[-1])


if __name__ == "__main__":
    main()
