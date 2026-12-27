# -*- coding: utf-8 -*-
"""מה נשאר ומה יורד: גמגומים, טייקים כפולים, משפטים שלא הושלמו, ובניית רשימת החיתוכים."""
import numpy as np

import speech
from common import FPS
from hebrew import (HANGING, REDUPLICATION, SELF_TALK, SELF_TALK_CORE, STOP, STRONG_HANGING, ends_sentence, is_cutoff, is_filler, norm, similar)

RED = {norm(w) for w in REDUPLICATION}
TALK = {norm(w) for w in SELF_TALK}
TALK_CORE = {norm(w) for w in SELF_TALK_CORE}
STOPN = {norm(w) for w in STOP}
HANG = {norm(w) for w in HANGING}
OPEN = {norm(w) for w in STRONG_HANGING | set("שהם שהוא שהיא שהן שזה שאני שאתה שאנחנו שאתם שיש שאין".split())}          # משפט לא יכול להיגמר בהן

WHY = {"filler": "היסוס", "retake": "טייק כפול", "stutter": "גמגום", "abandoned": "משפט שלא הושלם", "selftalk": "הערה לעצמי",
       "quiet": "דיבור חלש ברקע", "user": "הוצאת מהסרטון"}


def build_tokens(asr, isl_levels=None):
    """מילים עם זמנים מהודקים לגבולות הדיבור האמיתיים. מחזיר גם קטעי קול בלי מילים."""
    toks, junk = [], []
    levels = []
    for k, isl in enumerate(asr["islands"]):
        ws = [w for w in isl["words"] if norm(w["t"]) or is_cutoff(w["t"])]
        lvl = isl_levels[k] if isl_levels and k < len(isl_levels) else None
        if not ws:
            junk.append([isl["s"], isl["e"]])
            continue
        if lvl is not None:
            levels.append(lvl)
        s, e = isl["s"], isl["e"]
        n = len(ws)
        # גבולות פנימיים עולים, בתוך הקטע
        cuts = [s]
        for i in range(1, n):
            c = (ws[i - 1]["b"] + ws[i]["a"]) / 2 if abs(ws[i]["a"] - ws[i - 1]["b"]) < 0.5 else ws[i]["a"]
            cuts.append(c)
        cuts.append(e)
        weights = np.array([max(1.5, len(norm(w["t"]))) for w in ws], float)
        even = s + np.concatenate([[0], np.cumsum(weights) / weights.sum()]) * (e - s)
        bad = any(cuts[i + 1] - cuts[i] < 0.03 for i in range(n)) or any(not (s <= c <= e) for c in cuts)
        if bad:
            cuts = [0.5 * (min(max(c, s), e) + ev) for c, ev in zip(cuts, even)]
            for i in range(1, n + 1):
                cuts[i] = max(cuts[i], cuts[i - 1] + 0.02)
            cuts[-1] = max(e, cuts[-1])
        for i, w in enumerate(ws):
            toks.append({"t": w["t"], "a": round(cuts[i], 3), "b": round(cuts[i + 1], 3), "p": w["p"], "isl": k,
                         "alt": w.get("alt"), "near": w.get("near"), "fix": w.get("fix"), "sure": w.get("sure"), "lvl": lvl})
    med = float(np.median(levels)) if levels else -20.0
    return toks, junk, med


def spoken(t):
    """המילה באמת נאמרה במלואה. כפילות שהתמלול המציא מתפרסת על זמן של מילה אחת, ואסור לחתוך בתוכה."""
    return t["b"] - t["a"] >= 0.058 * max(3, len(norm(t["t"])))


def _weight(t):
    n = norm(t["t"])
    if is_cutoff(t["t"]) or not n:
        return 0.0
    return 0.6 if (len(n) <= 2 or n in STOPN) else 1.0


def coverage(A, B):
    """איזה חלק מ-A נאמר שוב, באותו סדר, ב-B."""
    na, nb = [norm(t["t"]) for t in A], [norm(t["t"]) for t in B]
    wa = [_weight(t) for t in A]
    tot = sum(wa)
    if not tot or not nb:
        return (1.0 if not tot else 0.0), 0
    prev = [0.0] * (len(nb) + 1)
    reach = [0] * (len(nb) + 1)
    for i, a in enumerate(na):
        cur, r = [0.0], [0]
        for j, b in enumerate(nb):
            s = similar(a, b)
            m = prev[j] + (wa[i] * s if s >= 0.72 else -1)
            best = max(m, prev[j + 1], cur[j])
            if best == m:
                r.append(j + 1)
            elif best == prev[j + 1]:
                r.append(reach[j + 1])
            else:
                r.append(r[j])
            cur.append(best)
        prev, reach = cur, r
    return prev[-1] / tot, reach[-1]


def find_cuts(toks, med_level=-20.0):
    """מסמן לכל מילה סיבת חיתוך (או כלום). מחזיר גם רשימת ספקות שדורשים שיקול דעת."""
    n = len(toks)
    why = [None] * n
    doubts = []

    def gap(i, j):
        return toks[j]["a"] - toks[i]["b"]

    for i, t in enumerate(toks):
        if is_filler(t["t"]):
            why[i] = "filler"

    # קטעים שלמים: הערות לעצמי ודיבור חלש
    i = 0
    while i < n:
        j = i
        while j + 1 < n and toks[j + 1]["isl"] == toks[i]["isl"]:
            j += 1
        before = gap(i - 1, i) if i else 9
        after = gap(j, j + 1) if j + 1 < n else 9
        ns = [norm(toks[k]["t"]) for k in range(i, j + 1)]
        if (all(w in TALK for w in ns) and any(w in TALK_CORE for w in ns) and len(ns) <= 5
                and before >= 0.45 and after >= 0.45):
            for k in range(i, j + 1):
                why[k] = why[k] or "selftalk"
        lvl = toks[i].get("lvl")
        if lvl is not None and lvl < med_level - 13 and before >= 0.35 and after >= 0.35:
            for k in range(i, j + 1):
                why[k] = why[k] or "quiet"
        i = j + 1

    # טייקים כפולים: המילים מ-i עד j נאמרות שוב מ-j והלאה
    live = [k for k in range(n) if why[k] is None]
    m = len(live)
    seq = [toks[k] for k in live]
    nn = [norm(t["t"]) for t in seq]
    marks = [None] * m
    for j in range(1, m):
        pause = seq[j]["a"] - seq[j - 1]["b"]
        best = None
        lo = max(0, j - 420)
        for i in range(j - 1, lo - 1, -1):
            L = j - i
            # מילה שנקטעה באמצע וחזרה מההתחלה: "מכנ- מכניסים"
            broken = L == 1 and is_cutoff(seq[i]["t"]) and 0 < len(nn[i]) < len(nn[j]) and nn[j].startswith(nn[i])
            like = similar(nn[i], nn[j])
            # המילה הראשונה נשמעה קצת אחרת ("שילכו" במקום "שלחו"): רק אם אחריה אותו משפט ממש
            blur = 0.7 <= like < 0.8 and L >= 4 and pause >= 0.6
            if not broken and like < 0.8 and not blur:
                continue
            if L >= 2 and j + 1 < m:
                nxt = max(similar(nn[i + 1], nn[j + 1]), similar(nn[i + 1], nn[min(j + 2, m - 1)]) * 0.95)
                if nxt < 0.7 and not is_cutoff(seq[i + 1]["t"]):
                    continue
            A = seq[i:j]
            if L > 14 and coverage(seq[i:i + 12], seq[j:j + 24])[0] < 0.45:
                continue
            cov, reach = coverage(A, seq[j: j + int(1.6 * L) + 5])
            if blur and (cov < 0.9 or reach > L + 1):
                continue
            cut_end = is_cutoff(seq[j - 1]["t"]) or nn[j] == nn[i][:1] + nn[i]          # "שלחו למי ש- שלחו" נכתב "שלחו למי ששלחו"
            done = ends_sentence(seq[j - 1]["t"]) and not cut_end
            ok = False
            # "...לערבב את השטן. השטן הוא לא טיפש": סוף של משפט והתחלה של הבא, לא חזרה.
            # חזרה אמיתית אחרי נקודה היא רק כשהמילה עמדה לבד: "קודם. קודם מכניסים"
            alone = i == 0 or ends_sentence(seq[i - 1]["t"]) or seq[i]["a"] - seq[i - 1]["b"] >= 0.6
            if L == 1 and done and not alone:
                ok = False
            elif L == 1:
                w = nn[i]
                if cut_end:
                    ok = True
                elif w in RED:
                    ok = False
                elif w in STOPN:
                    ok = similar(nn[i], nn[j]) >= 0.95 and not done
                else:
                    ok = similar(nn[i], nn[j]) >= 0.95 and (pause >= 0.28 or (not done and spoken(seq[i]) and spoken(seq[j])))
            elif L == 2:
                ok = cov >= 0.95 and (pause >= 0.22 or cut_end or nn[j - 1] in STOPN or all(spoken(t) for t in seq[i:j + 2])) and not (done and pause < 0.6)
                ok = ok and not (nn[i] in RED and nn[i + 1] in RED)
            else:
                if cov >= 0.86:
                    ok = pause >= 0.22 or cut_end or not done
                elif cov >= 0.68:
                    ok = pause >= 0.8 or cut_end
                    if not ok and pause >= 0.4:
                        doubts.append({"kind": "retake", "i": live[i], "j": live[j], "cov": round(cov, 2)})
                elif L > 25 and cov >= 0.5 and pause >= 0.8:
                    ok = True          # סרטון שלם שצולם פעמיים בניסוח מעט שונה
            if ok and (best is None or i < best[0]):
                best = (i, L)
        if best:
            for k in range(best[0], j):
                marks[k] = "stutter" if best[1] <= 2 and pause < 0.6 else "retake"
    for k, w in zip(live, marks):
        if w:
            why[k] = w

    # התחלה חוזרת שננטשה: "משפט שלם. [תחילת אותו משפט...] משפט הבא"
    ph = _phrases(toks, why)
    for x in range(1, len(ph)):
        (pi, pj), (i, j) = ph[x - 1], ph[x]
        L = j - i
        cut_end = is_cutoff(toks[j - 1]["t"])
        if not 2 <= L <= 7 or L >= pj - pi or (ends_sentence(toks[j - 1]["t"]) and not cut_end):
            continue
        # רק אם זו בדיוק ההתחלה של המשפט הצמוד שלפניו, מילה במילה, ואחריה הפסקה
        same = all(similar(norm(toks[pi + k]["t"]), norm(toks[i + k]["t"])) >= 0.85 or (k == L - 1 and cut_end) for k in range(L))
        if same and (j >= n or gap(j - 1, j) >= 0.35):
            for k in range(i, j):
                why[k] = "retake"

    # התחלה שננטשה ונאמרה מיד מחדש בסדר אחר: "שלחו לפני..." ואחריו "שלחו למי שעומד לפני משהו קשה"
    ph = _phrases(toks, why)
    for (i, j), (a, b) in zip(ph, ph[1:]):
        A, B = ([norm(t["t"]) for t in toks[x:y]] for x, y in ((i, j), (a, b)))
        if 2 <= j - i <= 4 < b - a and A[-1] in HANG and not ends_sentence(toks[j - 1]["t"]) and similar(A[0], B[0]) >= 0.9 and _within(A, B):
            for k in range(i, j):
                why[k] = "retake"

    # משפט שנקטע ("שלחו את זה למי ש...") ואחריו הפסקה – הכרעה בשלב הבא
    for i, j in _phrases(toks, why):
        if j >= n:
            if is_cutoff(toks[j - 1]["t"]):
                for k in range(i, j):
                    why[k] = "abandoned"
            continue
        last = toks[j - 1]
        nxt = next((k for k in range(j, n) if why[k] is None), None)
        if nxt is None:
            continue
        # גם בלי שלוש נקודות: "שלחו את זה למי שהם", הפסקה, "תעבירו למי ש..."
        left = norm(last["t"]) in OPEN and not ends_sentence(last["t"]) and any(len(norm(t["t"])) > 2 and norm(t["t"]) == norm(u["t"]) for t in toks[i:j - 1] for u in toks[nxt:nxt + 3])
        if not is_cutoff(last["t"]) and not left:
            continue
        pause = toks[nxt]["a"] - last["b"]
        if pause >= 0.5 and j - i <= 12:
            doubts.append({"kind": "abandoned", "i": i, "j": j, "next": nxt, "pause": round(pause, 2)})
    return why, doubts


def _within(A, B):
    """כל המילים של A נאמרות שוב ב-B, באותו סדר."""
    rest = iter(B)
    return all(any(similar(a, b) >= 0.85 for b in rest) for a in A)


def _phrases(toks, why):
    """רצפים שנשארו, מופרדים בסוף משפט, בהפסקה ארוכה או בחיתוך."""
    out, i, n = [], 0, len(toks)
    while i < n:
        if why[i]:
            i += 1
            continue
        j = i + 1
        while j < n and not why[j] and toks[j]["a"] - toks[j - 1]["b"] < 0.6 and not (
                ends_sentence(toks[j - 1]["t"]) and not is_cutoff(toks[j - 1]["t"])):
            j += 1
        out.append((i, j))
        i = j
    return out


def guess_abandoned(toks, d):
    """בלי מודל שפה: הפסקה ארוכה אחרי 'ש...' ומשפט חדש שמתחיל בפועל/פנייה = המשפט הקודם ננטש."""
    first = norm(toks[d["i"]]["t"])
    nxt = norm(toks[d["next"]]["t"])
    same_mood = first[:1] == nxt[:1] or (first.endswith("ו") and nxt.endswith("ו"))
    return d["pause"] >= 1.2 and same_mood


# ---------- רשימת החיתוכים ----------

PAUSE_SENT, PAUSE_MID = 0.30, 0.17
LEAD_FIRST, TAIL_LAST = 0.12, 0.25          # הסרטון נגמר עם המילה האחרונה: בלי תוספת שגורמת לצופה לגלול
LOGOS, LOGOS_MIN, LOGOS_MAX = 3.0, 2.6, 4.2


def edl(lines, islands, junk, ends, env, frames):
    """קטעים לשימור בפריימים: [[from, to], ...]. חותכים רק בשקט, או בנקודה השקטה ביותר בין מילים."""
    dur = frames / FPS
    kept = sorted(([l["a"], l["b"]] for l in lines if not l.get("cut")), key=lambda r: r[0])
    gone = sorted([[l["a"], l["b"]] for l in lines if l.get("cut")] + [list(j) for j in junk])
    if not kept:
        return []
    speech_isl = [i[:2] for i in islands]

    def touches_edge(t):
        return any(abs(t - s) < 0.02 or abs(t - e) < 0.02 for s, e in speech_isl)

    # מקום שבו המשתמש פיצל כבר נקבע בנקודה השקטה: חיפוש נוסף היה מחזיר חלק מהמילה שהוציאו
    split_at = {l["a"] for l in lines if l.get("qa")} | {l["b"] for l in lines if l.get("qb")}

    def refine(t):
        return t if touches_edge(t) or any(abs(t - q) < 0.002 for q in split_at) else speech.quietest(env, t - 0.07, t + 0.07)

    pieces = []
    for a, b in kept:
        for s, e in speech_isl:
            x, y = max(a, s), min(b, e)
            if y - x < 0.03:
                continue
            segs = [[x, y]]
            for ga, gb in gone:
                nxt = []
                for p, q in segs:
                    if gb <= p + 0.01 or ga >= q - 0.01:
                        nxt.append([p, q])
                        continue
                    if ga > p + 0.03:
                        nxt.append([p, ga])
                    if gb < q - 0.03:
                        nxt.append([gb, q])
                segs = nxt
            pieces += segs
    pieces.sort()
    merged = []
    for p in pieces:
        if merged and p[0] - merged[-1][1] < 0.03 and not any(ga < p[0] - 0.005 and gb > merged[-1][1] + 0.005 for ga, gb in gone):
            merged[-1][1] = max(merged[-1][1], p[1])
        else:
            merged.append(list(p))
    if not merged:
        return []

    sounds = sorted(speech_isl + [list(j) for j in junk])

    def room_after(t):
        """כמה שקט אמיתי יש אחרי t."""
        nx = [s for s, e in sounds if s >= t - 0.015]
        inside = any(s < t - 0.015 < e - 0.03 for s, e in sounds)
        return 0.0 if inside else max(0.0, (min(nx) if nx else dur) - t - 0.03)

    def room_before(t):
        pv = [e for s, e in sounds if e <= t + 0.015]
        inside = any(s + 0.03 < t + 0.015 < e for s, e in sounds)
        return 0.0 if inside else max(0.0, t - (max(pv) if pv else 0.0) - 0.03)

    out = []
    start = merged[0][0] - min(LEAD_FIRST, room_before(merged[0][0]))
    for k in range(len(merged)):
        e = merged[k][1]
        if k + 1 == len(merged):
            out.append([start, min(dur, e + min(TAIL_LAST, room_after(e)))])
            break
        s2 = merged[k + 1][0]
        between = any(ga < s2 - 0.01 and gb > e + 0.01 for ga, gb in gone)
        target = PAUSE_SENT if any(abs(e - t) < 0.12 for t in ends) else PAUSE_MID
        if not between and s2 - e <= target + 0.08:
            continue_from = None
        else:
            ra, rb = room_after(e), room_before(s2)
            tail = min(ra, target * 0.62)
            lead = min(rb, target - tail)
            tail = min(ra, max(tail, target - lead))
            end = e + tail if ra > 0 else refine(e)
            begin = s2 - lead if rb > 0 else refine(s2)
            out.append([start, end])
            continue_from = begin
        if continue_from is not None:
            start = continue_from
    fr = []
    for a, b in out:
        fa, fb = int(np.floor(a * FPS + 0.15)), int(np.ceil(b * FPS - 0.15))
        fa, fb = max(0, fa), min(frames, fb)
        if fr and fa < fr[-1][1]:
            fa = fr[-1][1]
        if fb - fa >= 3:
            if fr and fa == fr[-1][1]:
                fr[-1][1] = fb
            else:
                fr.append([fa, fb])
    return fr


def to_out(segs, t):
    """זמן בצילום המקורי -> זמן בסרטון הערוך."""
    acc = 0
    f = t * FPS
    for a, b in segs:
        if f < a:
            return acc / FPS
        if f <= b:
            return (acc + f - a) / FPS
        acc += b - a
    return acc / FPS


def to_src(segs, t):
    acc = 0
    f = t * FPS
    for a, b in segs:
        if f < acc + (b - a):
            return (a + f - acc) / FPS
        acc += b - a
    return segs[-1][1] / FPS if segs else 0.0


def total(segs):
    return sum(b - a for a, b in segs) / FPS


def logos_at(total, times):
    """מתי הלוגואים של הסיום נכנסים: יחד עם אחת הכתוביות האחרונות, כשהדובר עוד מדבר."""
    near = [a for _, a, _ in times if LOGOS_MIN <= total - a <= LOGOS_MAX]
    return round(min(near, key=lambda a: abs(total - a - LOGOS)) if near else max(total - LOGOS, total / 2), 3)


def caption_times(lines, segs):
    """מתי כל כתובית על המסך בסרטון הערוך."""
    out = []
    live = [l for l in lines if not l.get("cut")]
    end_all = total(segs)
    for l in live:
        s, e = to_out(segs, l["a"] + 0.001), to_out(segs, l["b"] - 0.001)
        out.append([l["id"], max(0.0, s - 0.06), e + 0.22])
    if out and out[0][1] < 0.5:
        out[0][1] = 0.0
    for k in range(len(out)):
        if k + 1 < len(out):
            nx = out[k + 1][1]
            if out[k][2] > nx or nx - out[k][2] < 0.4:
                out[k][2] = nx
        else:
            out[k][2] = min(end_all, out[k][2] + 0.5)
    return [[i, round(a, 3), round(max(b, a + 0.05), 3)] for i, a, b in out]
