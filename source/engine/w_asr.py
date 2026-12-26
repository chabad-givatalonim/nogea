# -*- coding: utf-8 -*-
"""תהליך תמלול.
מעבר 1: כל ההקלטה ברצף – טקסט ופיסוק טובים.
מעבר 2: כל קטע דיבור בנפרד – חושף טייקים כפולים שהמודל "מיישר" במעבר הראשון.
שימוש: w_asr.py <work_dir>   (קורא voice_raw.wav + islands.json, כותב asr.json)
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from common import MODELS, read_json, write_json
from hebrew import norm, similar
from media import resample16

SR = 16000
FIX_LEAD, FIX_GAP = 7.0, 3.5         # מתי מותר להחליף מילה לא קיימת בלי לשאול
NEAR_GAP = 9.0                       # פער קטן מזה: יש מילה אמיתית שמתאימה לקול, והמקום מסומן לבדיקה


def say(stage, value):
    print("P %s %.3f" % (stage, value), flush=True)


def words_of(segments):
    out = []
    for g in segments:
        for w in g.words or []:
            t = w.word.strip()
            if t:
                out.append({"t": t, "a": float(w.start), "b": float(w.end), "p": round(float(w.probability), 3)})
    return out


def pack(islands, max_len=27.0, gap=1.0, lead=0.15, tail=0.22):
    """מסדר קטעים לחלונות כך שקטעים סמוכים (טייקים חוזרים) לעולם אינם באותו חלון."""
    need = sum(e - s + gap + lead + tail for s, e, *_ in islands)
    k = max(3, int(np.ceil(need / max_len)) + 1)
    while True:
        wins, length = [[] for _ in range(k)], [0.3] * k
        ok = True
        for i, isl in enumerate(islands):
            w = i % k
            d = isl[1] - isl[0] + lead + tail + gap
            if length[w] + d > 29.5 and wins[w]:
                ok = False
                break
            wins[w].append(i)
            length[w] += d
        if ok or k >= len(islands):
            return [w for w in wins if w]
        k += 1


def split_long(islands, env_quiet, limit=22.0):
    """קטע ארוך מאוד בלי הפסקה מפוצל בנקודה השקטה ביותר."""
    out = []
    for isl in islands:
        s, e = isl[0], isl[1]
        while e - s > limit:
            c = env_quiet(s + limit * 0.6, s + limit)
            out.append([s, c])
            s = c
        out.append([s, e])
    return out


def merge_text(pieces, full):
    """מיישר בין שני המעברים: המילים והזמנים מהמעבר לפי קטעים, הניסוח והפיסוק מהמעבר הרציף.
    מילה ברורה שנשמעה רק במעבר הרציף, צמוד למשפט שנשמע בשניהם ("הוא" לפני "בא איתך"), נכנסת ומסומנת לבדיקה."""
    P = [w for p in pieces for w in p]
    F = full
    n, m = len(P), len(F)
    if not n or not m:
        return
    a = [norm(w["t"]) for w in P]
    b = [norm(w["t"]) for w in F]
    INF = -1e9
    S = np.full((n + 1, m + 1), INF, np.float32)
    B = np.zeros((n + 1, m + 1), np.int8)
    S[0, :] = -0.7 * np.arange(m + 1)
    B[0, 1:] = 2
    S[:, 0] = -0.35 * np.arange(n + 1)
    B[1:, 0] = 1
    for i in range(1, n + 1):
        ta = P[i - 1]["a"]
        for j in range(1, m + 1):
            far = abs(ta - F[j - 1]["a"]) > 6
            if far:
                match = INF
            else:
                sim = similar(a[i - 1], b[j - 1])
                match = S[i - 1, j - 1] + (2 * sim - 0.7)
            up, left = S[i - 1, j] - 0.35, S[i, j - 1] - 0.7
            best = max(match, up, left)
            S[i, j] = best
            B[i, j] = 0 if best == match else (1 if best == up else 2)
    i, j, pair, only = n, m, {}, []
    while i > 0 and j > 0:
        if B[i, j] == 0:
            p, f = P[i - 1], F[j - 1]
            sim = similar(a[i - 1], b[j - 1])
            if sim >= 0.999:
                p["t"] = f["t"]
                p["p"] = round(max(p["p"], f["p"]), 3)
                pair[j - 1] = i - 1
            elif sim >= 0.45:
                p["alt"] = f["t"] if p["p"] >= f["p"] + 0.12 else p["t"]
                if p["p"] < f["p"] + 0.12:
                    p["t"], p["p"] = f["t"], f["p"]
            i, j = i - 1, j - 1
        elif B[i, j] == 1:
            i -= 1
        else:
            only.append((i, j - 1))
            j -= 1
    home = [k for k, p in enumerate(pieces) for _ in p]
    for i, j in only + [(0, q) for q in reversed(range(j))]:
        f = F[j]
        if f["p"] < 0.95 or not b[j] or b[j] in a[max(0, i - 1): i + 1]:          # מילה כפולה היא גמגום, לא מילה חסרה
            continue
        if i < n and pair.get(j + 1) == i and P[i]["a"] - 0.15 <= f["b"] <= P[i]["b"]:
            k, by, after = home[i], P[i], 0
        elif i and pair.get(j - 1) == i - 1 and P[i - 1]["a"] <= f["a"] <= P[i - 1]["b"] + 0.15:
            k, by, after = home[i - 1], P[i - 1], 1
        else:
            continue
        at = next(x for x, w in enumerate(pieces[k]) if w is by) + after
        pieces[k].insert(at, {"t": f["t"], "a": round(f["a"], 3), "b": round(f["b"], 3), "p": 0.6})


def second_look(model, x, pieces, limit=8, debug=None):
    """מילה שלא קיימת בעברית ("מגלדת"): בודקים מול הקול אילו מילים אמיתיות דומות מתאימות לאותו רגע.
    מילה ממשפחה של מילה אחרת בסרטון ("קרים" כשמדברים על "קר") סבירה יותר.
    near = עד שתי הצעות, הטובה קודם; sure = אין מילה אחרת שמתקרבת, כלומר המילה נשמעה נכון ופשוט נדירה.
    fix = ההצעה הראשונה מובילה בפער גדול, ורק אז היא נכנסת לסרטון לבד (והמקום נשאר מסומן). בבדיקה על 48 מילים מהסרטונים
    הקיימים רק כמחצית מההצעות הראשונות היו נכונות, אבל כל ארבע ההצעות שעברו את הסף הזה היו נכונות.
    הבדל של כתיב בלבד ("שילחו") מתוקן לבד."""
    import ctranslate2
    import lexicon
    from faster_whisper.tokenizer import Tokenizer
    L = [w for p in pieces for w in p]
    odd = sorted((k for k, w in enumerate(L) if not lexicon.known(w["t"])), key=lambda k: L[k]["p"])[:limit]
    jobs = []
    for k in sorted(odd):
        cand = lexicon.alike(L[k]["t"], 32)
        if not cand:
            continue
        a = b = k
        while a > 0 and L[k]["a"] - L[a - 1]["a"] < 4 and L[a]["a"] - L[a - 1]["b"] < 1.0:
            a -= 1
        while b + 1 < len(L) and L[b + 1]["b"] - L[k]["b"] < 3 and L[b + 1]["a"] - L[b]["b"] < 1.0:
            b += 1
        jobs.append((k, a, b, cand, x[int(max(0, L[a]["a"] - 0.2) * SR): int((L[b]["b"] + 0.25) * SR)]))
    tok = Tokenizer(model.hf_tokenizer, model.model.is_multilingual, task="transcribe", language="he")
    said = [lexicon.family([w["t"]]) for w in L]
    for q, (k, a, b, cand, clip) in enumerate(jobs):
        say("look", q / len(jobs))
        topic = set().union(*(s for i, s in enumerate(said) if i != k))
        # חלון קצר סביב המילה בלבד: פענוח הקול הוא החלק האיטי, וההשוואה עצמה מהירה
        feat = model.feature_extractor(np.concatenate([clip, np.zeros(int(1.5 * SR), np.float32)]))
        n = max(20, len(clip) // 320)
        enc = np.array(model.encode(feat[:, :min(3000, feat.shape[-1] // 2 * 2)]).to_device(ctranslate2.Device.cpu).to(ctranslate2.DataType.float32))
        view = ctranslate2.StorageView.from_array(np.ascontiguousarray(enc[:, :n]))

        def score(t):
            ws = [w["t"] for w in L[a:b + 1]]
            ws[k - a] = t
            r = model.model.align(view, tok.sot_sequence, [tok.encode(" " + " ".join(ws))], view.shape[1])[0]
            return float(np.sum(np.log(np.maximum(r.text_token_probs, 1e-6))))
        me = score(L[k]["t"])
        rank = sorted(((score(lexicon.dress(L[k]["t"], c)) - 2 * d + 4 * (lexicon.stem(c) in topic), c, d) for c, d in cand), reverse=True)
        top, word, dist = rank[0]
        lead = top - rank[1][0] if len(rank) > 1 else 0.0
        if debug is not None:
            debug.append((L[k]["t"], round(me, 1), [(lexicon.spell(c), round(s, 1), d) for s, c, d in rank[:7]]))
        if lexicon.respelled(L[k]["t"], word) and top + 2 * dist > me - 4:
            L[k]["t"] = lexicon.dress(L[k]["t"], word)
            L[k].pop("alt", None)
        elif top > me - NEAR_GAP and not lexicon.kin(L[k]["t"], word):
            L[k]["near"] = [lexicon.spell(c) for s, c, _ in rank[:2] if s > top - 6]
            if lead >= FIX_LEAD and top > me - FIX_GAP:
                L[k]["fix"] = 1
        else:
            L[k]["sure"] = 1


def main():
    work = Path(sys.argv[1])
    from faster_whisper import WhisperModel
    say("load", 0)
    model = WhisperModel(str(MODELS / "whisper-he-turbo"), device="cpu", compute_type="int8", cpu_threads=min(8, os.cpu_count() or 4))
    x = resample16(work / "voice_raw.wav")
    j = read_json(work / "islands.json")
    islands = [i[:2] for i in j["islands"]]
    dur = len(x) / SR
    t0 = time.time()
    kw = dict(language="he", beam_size=5, word_timestamps=True, condition_on_previous_text=False)
    segs, _ = model.transcribe(x, **kw)
    full = []
    for g in segs:
        full += words_of([g])
        say("full", min(1.0, g.end / dur))
    t1 = time.time()

    env = np.load(work / "env.npy")
    import speech
    islands = split_long(islands, lambda a, b: speech.quietest(env, a, b))
    pieces = [[] for _ in islands]
    wins = pack(islands)
    for k, idx in enumerate(wins):
        buf, place, pos = [np.zeros(int(0.3 * SR), np.float32)], [], 0.3
        for i in idx:
            s, e = max(0.0, islands[i][0] - 0.15), min(dur, islands[i][1] + 0.22)
            if i:
                s = max(s, (islands[i - 1][1] + islands[i][0]) / 2)
            if i + 1 < len(islands):
                e = min(e, (islands[i][1] + islands[i + 1][0]) / 2)
            seg = x[int(s * SR): int(e * SR)]
            place.append((i, pos, pos + len(seg) / SR, s))
            buf += [seg, np.zeros(int(1.0 * SR), np.float32)]
            pos += len(seg) / SR + 1.0
        segs, _ = model.transcribe(np.concatenate(buf), **kw)
        for w in words_of(segs):
            mid = (w["a"] + w["b"]) / 2 if w["b"] - w["a"] < 0.6 else w["b"] - 0.15
            best = min(place, key=lambda p: 0 if p[1] <= mid <= p[2] else min(abs(mid - p[1]), abs(mid - p[2])))
            i, p0, p1, s = best
            w["a"] = round(min(max(w["a"], p0), p1) - p0 + s, 3)
            w["b"] = round(min(max(w["b"], p0), p1) - p0 + s, 3)
            pieces[i].append(w)
        say("pieces", (k + 1) / len(wins))
    for p in pieces:
        p.sort(key=lambda w: w["a"])
    merge_text(pieces, full)
    t2 = time.time()
    try:
        second_look(model, x, pieces)
    except Exception as e:  # noqa: BLE001 – הצעות לתיקון הן תוספת, לא תנאי
        print("W second look", repr(e), file=sys.stderr)
    write_json(work / "asr.json", {
        "full": full, "islands": [{"s": s, "e": e, "words": p} for (s, e), p in zip(islands, pieces)],
        "took": [round(t1 - t0, 1), round(t2 - t1, 1), round(time.time() - t2, 1)]})
    say("done", 1)


if __name__ == "__main__":
    main()
