# -*- coding: utf-8 -*-
"""חלוקה לכתוביות: כל כתובית היא יחידת משמעות אחת. בחירה מיטבית (תכנון דינמי) לפי מבנה המשפט, הפסקות ואורך."""
import re

import numpy as np

from hebrew import (HANGING, OPENERS, STOP, STRONG_HANGING, bare, clean_caption_word, ends_sentence, is_cutoff, norm)

HANG = {norm(w) for w in HANGING}
STRONG = {norm(w) for w in STRONG_HANGING}
OPEN = {norm(w) for w in OPENERS}
STOPN = {norm(w) for w in STOP}

HARD_PAUSE = 0.6       # הפסקה כזו בדיבור מפרידה תמיד
MAX_CHARS, MAX_WORDS = 34, 7
UNBREAKABLE = 8.5

# כמה חזק הקשר בין מילה למילה שהיא תלויה בה (10 = אסור להפריד)
TIGHT = {"compound:smixut": 10, "fixed": 10, "flat": 10, "flat:name": 10, "goeswith": 10, "compound:affix": 10, "case": 10,
         "case:gen": 10, "case:acc": 10, "det": 9, "nummod": 9, "cc": 9, "mark": 8, "mark:q": 5, "amod": 8, "cop": 7, "nsubj:cop": 5,
         "aux": 7, "nmod:poss": 8.5, "nsubj": 4, "nsubj:pass": 4, "obj": 4.8, "iobj": 4.8, "xcomp": 4.8, "obl": 3.4, "nmod": 4.4, "nmod:npmod": 5,
         "obl:npmod": 4, "obl:tmod": 2.6, "nmod:tmod": 3, "acl:relcl": 3.2, "acl": 3.2, "ccomp": 2.6, "csubj": 2.5, "advcl": 1.2,
         "conj": 1.6, "parataxis": 0.4, "appos": 2.4, "dep": 2.6, "discourse": 1.5, "vocative": 1.2, "dislocated": 1.0, "advmod": 5}
NEG = {"לא", "אל", "אינ", "אי", "בלי", "אינו", "אינה", "אינכ"}

COMMON_PHRASES = [
    "בית המקדש", "בית כנסת", "בית הכנסת", "בית מדרש", "בית המדרש", "בית חבד", "ראש השנה", "יום כיפור", "יום הכיפורים", "שמחת תורה", "משה רבינו",
    "משה רבנו", "אברהם אבינו", "יצחק אבינו", "יעקב אבינו", "שרה אמנו", "רחל אמנו", "רבקה אמנו", "לאה אמנו", "דוד המלך", "שלמה המלך", "הקדוש ברוך הוא",
    "הקדוש ברוך", "ברוך הוא", "ברוך השם", "בעזרת השם", "אם ירצה השם", "עם ישראל", "ארץ ישראל", "בני ישראל", "כלל ישראל", "אהבת ישראל", "ספר תורה",
    "מתן תורה", "הר סיני", "ים סוף", "קריעת ים סוף", "יציאת מצרים", "ארון הברית", "ארון הקודש", "לוחות הברית", "עשרת הדיברות", "כהן גדול", "הכהן הגדול",
    "קודש הקודשים", "קודש קודשים", "אדם הראשון", "אדם וחוה", "גן עדן", "נר חנוכה", "נרות חנוכה", "נרות שבת", "שבת קודש", "פרשת השבוע", "השגחה פרטית",
    "יצר הרע", "היצר הרע", "יצר הטוב", "נפש האלוקית", "הנפש האלוקית", "הנפש הבהמית", "הרבי מליובאוויטש", "האדמור הזקן", "אדמור הזקן", "הבעל שם טוב",
    "בעל שם טוב", "הצמח צדק", "זיכרונם לברכה", "זכרונם לברכה", "זכר צדיק לברכה", "זכותו תגן", "כל כך", "כל אחד", "כל יום", "כל רגע", "כל מה", "כל מי", "אף אחד",
    "אף פעם", "שום דבר", "בדיוק כמו", "יותר מדי", "על ידי", "על מנת", "אף על פי", "על פי", "למרות הכל", "קודם כל", "חוץ מזה", "בסוף היום", "כמה פעמים",
    "בין אדם לחברו", "פיקוח נפש", "מסירות נפש", "לך לך", "עולם הבא", "העולם הבא", "העולם הזה", "עולם הזה", "מלך המשיח", "מלכות יוון", "פך השמן", "שמן זית",
]
PHR = [[norm(x) for x in p.split()] for p in COMMON_PHRASES]


PRONS = {"מה", "מי", "במה", "למה", "למי", "ממה", "ממי", "במי", "כל", "זה", "כמה", "מהש", "כמו", "איפה", "היכנ", "לאנ", "מאיפה", "איכ", "מתי", "כפי", "ככל"}
# מילים קלות שנצמדות תמיד למה שלפניהן: "אוהבים אותו", "אמר לי", "הרגע הזה"
LIGHT = {norm(w) for w in ("אותו אותה אותם אותן אותי אותך אותנו אתכם לו לה לי לך להם להן לנו לכם שלו שלה שלי שלך שלהם שלהן שלנו שלכם בו בה בי בך בהם בהן בנו בכם "
                           "איתו איתה איתי איתך איתם איתנו איתכם עליו עליה עליי עליך עליהם עלינו עליכם ממנו ממנה ממני ממך מהם מאיתנו מכם אליו אליה אליי אליך אליהם אלינו אליכם "
                           "הזה הזאת הזו האלה האלו ההוא ההיא").split()}


def _subtrees(toks):
    """טווח המילים שכל מילה 'מושכת' איתה במשפט."""
    n = len(toks)
    lo, hi = list(range(n)), list(range(n))
    for _ in range(n):
        moved = False
        for d, t in enumerate(toks):
            if not t or t["head"] < 0 or t["head"] == d or t["dep"] == "punct":
                continue
            h = t["head"]
            if lo[d] < lo[h]:
                lo[h], moved = lo[d], True
            if hi[d] > hi[h]:
                hi[h], moved = hi[d], True
        if not moved:
            break
    return lo, hi


def _phrase_glue(ns):
    """ביטויים מוכרים שאסור לפצל, גם אם המנתח הדקדוקי פספס."""
    glue = [0.0] * max(0, len(ns) - 1)
    for p in PHR:
        L = len(p)
        for i in range(len(ns) - L + 1):
            first = ns[i]
            if (first == p[0] or (len(first) > len(p[0]) and first.endswith(p[0]) and len(first) - len(p[0]) <= 3
                                  and all(c in "ומשהבכל" for c in first[: len(first) - len(p[0])]))) and ns[i + 1: i + L] == p[1:]:
                for k in range(i, i + L - 1):
                    glue[k] = 10.0
    return glue


def glue_costs(words, parse):
    """מחיר ההפרדה אחרי כל מילה (0 = מקום טבעי, 10 = אסור)."""
    n = len(words)
    ns = [norm(w) for w in words]
    cost = _phrase_glue(ns)
    toks = (parse or {}).get("tokens") or [None] * n
    if parse:
        cross = [[] for _ in range(max(0, n - 1))]
        lo_, hi_ = _subtrees(toks)
        for d, t in enumerate(toks):
            if not t or t["dep"] in ("punct", "root") or t["head"] < 0 or t["head"] == d:
                continue
            h = t["head"]
            v = TIGHT.get(t["dep"], 2.5)
            if t["dep"] == "advmod" and ns[d] in NEG:
                v = 10
            ht = toks[h]
            if t["dep"] in ("acl:relcl", "acl", "ccomp") and ht and h < d and (ht["pos"] == "PRON" or ns[h] in PRONS):
                v = 7.6
            if t["dep"] in ("nsubj", "obj", "obl") and t["pos"] == "PRON" and abs(h - d) == 1 and lo_[d] == hi_[d]:
                v = max(v, 6.5)
            lo, hi = min(h, d), max(h, d)
            edge = (lo_[d] - 1) if h < d else hi_[d]     # הגבול שבו הצירוף התלוי מתחיל/נגמר
            dist = hi - lo
            for k in range(lo, hi):
                near = 1.0 if (dist == 1 or k == edge) else 0.38
                if v >= 8 and dist <= 3:
                    near = max(near, 0.9)
                cross[k].append(v * near)
        for k, c in enumerate(cross):
            if c:
                c.sort(reverse=True)
                cost[k] = max(cost[k], c[0] + 0.12 * sum(c[1:4]))
        for a, b, _ in parse.get("ner", []):
            if b - a <= 4:
                for k in range(a, b):
                    cost[k] = max(cost[k], 9.5)
    for k in range(n - 1):
        w, nx = ns[k], ns[k + 1]
        if w in STRONG:
            cost[k] = max(cost[k], 9.0)
        elif w in HANG:
            cost[k] += 2.2
        if len(w) == 1 and w in "ומשהבכל":
            cost[k] = 10
        # "... שחומר | לא יכול": פתיח של משפט משועבד לא נשאר לבדו בסוף כתובית
        t = toks[k]
        if t and "ש" in (t.get("pre") or "") and k and cost[k] < 8 and nx not in OPEN:
            cost[k] += 1.0 if t["pos"] == "VERB" else 2.6
        # "האמת היא | שחומר לא יכול": אחרי הוא/היא מתחיל משפט חדש
        tn = toks[k + 1]
        if w in ("הוא", "היא") and tn and "ש" in (tn.get("pre") or ""):
            cost[k] = min(cost[k], 1.8)
        if nx in LIGHT and not _comma(words[k]):
            cost[k] = max(cost[k], 9.0)
        if nx in OPEN and cost[k] < 8:
            cost[k] = max(0.0, cost[k] - 1.6)
        if words[k].rstrip('"\'”').endswith((",", ";", ":", "–", "—")):
            cost[k] = min(cost[k], 0.4)
    return [round(float(min(10, c)), 2) for c in cost]


def segment(words, times, glue, parse=None):
    """מחזיר [(from, to)...] לרצף מילים אחד."""
    n = len(words)
    toks = (parse or {}).get("tokens") or [None] * n
    verb = [bool(t and t["pos"] == "VERB") for t in toks]
    out = []
    i = 0
    while i < n:
        j = i
        while j + 1 < n and not ends_sentence(words[j]) and times[j + 1][0] - times[j][1] < HARD_PAUSE:
            j += 1
        out += _best(words, times, glue, i, j, verb)
        i = j + 1
    return _join_fragments(out, words, times, glue)


def _join_fragments(segs, words, times, glue):
    """מילה בודדת שהופרדה רק בגלל הפסקה בצילום ("דם זה חום ... וחיות") חוזרת למשפט שלה; ההפסקה עצמה נחתכת."""
    segs, k = [list(s) for s in segs], 0
    while k < len(segs):
        a, b = segs[k]
        if b == a and len(segs) > 1:
            def fits(x, y):
                return y - x + 1 <= 6 and len(" ".join(words[x:y + 1])) <= 30
            closed = k == 0 or ends_sentence(words[a - 1]) or _comma(words[a - 1])
            if not closed and (words[a].startswith("ו") or glue[a - 1] >= 3.0) and fits(segs[k - 1][0], b):
                segs[k - 1][1] = b
                del segs[k]
                continue
            if k + 1 < len(segs) and not ends_sentence(words[b]) and not _comma(words[b]) and glue[b] >= 3.0 and fits(a, segs[k + 1][1]):
                segs[k + 1][0] = a
                del segs[k]
                continue
        k += 1
    return [tuple(s) for s in segs]


def _comma(w):
    return w.rstrip('"\'”').endswith((",", ";", ":", "–", "—")) and not is_cutoff(w)


def _seg_cost(words, times, i, j, whole, lo, hi, verb):
    text = " ".join(clean_caption_word(words[k], k == j) for k in range(i, j + 1))
    c, w = len(text), j - i + 1
    if w > 1 and (c > MAX_CHARS or w > MAX_WORDS):
        return 60.0 + 6 * max(0, c - MAX_CHARS)
    dur = times[j][1] - times[i][0]
    cost = 0.0
    left_ok, right_ok = i == lo or _comma(words[i - 1]), j == hi or _comma(words[j])
    # יחידה שלמה בפני עצמה ("תתחיל") מותר שתהיה קצרה
    soft = 0.3 if left_ok and right_ok and any(verb[k] or norm(words[k]) not in STOPN for k in range(i, j + 1)) else 1.0
    if c < 11:
        cost += soft * ((11 - c) / 4.5) ** 2
    elif c > 24:
        cost += ((c - 24) / 5.5) ** 2
    if w == 1 and not whole:
        cost += 2.6 * soft
    if dur < 0.75 and not whole:
        cost += (0.75 - dur) * 7 * soft
    if dur > 3.2:
        cost += (dur - 3.2) * 1.2
    if c / max(0.3, dur) > 21:
        cost += (c / max(0.3, dur) - 21) * 0.12
    # לא לחבר שני משפטים: פסיק באמצע הכתובית
    for k in range(i, j):
        if _comma(words[k]):
            left, right = k - i + 1, j - k
            if not left_ok or not right_ok:
                cost += 4.2            # סוף של משפט אחד עם התחלה של אחר
            elif left >= 2 and right >= 2 and times[k][1] - times[i][0] > 0.5 and times[j][1] - times[k + 1][0] > 0.5:
                cost += 2.4
            elif (left == 1 and verb[i]) or (right == 1 and verb[j]):
                cost += 1.8
    return cost + 1.1       # מחיר קבוע לכל כתובית: לא לפצל בלי סיבה


def _best(words, times, glue, i0, j0, verb):
    m = j0 - i0 + 1
    INF = 1e9
    best, back = [0.0] + [INF] * m, [0] * (m + 1)
    for e in range(1, m + 1):
        for s in range(max(0, e - 10), e):
            c = best[s] + _seg_cost(words, times, i0 + s, i0 + e - 1, s == 0 and e == m, i0, j0, verb)
            if s > 0:
                k = i0 + s - 1
                g = glue[k] if k < len(glue) else 0
                gap = times[k + 1][0] - times[k][1]
                b = g * 0.95 - 5.5 * max(0.0, gap - 0.08)
                if g >= UNBREAKABLE:
                    b += 40
                c += b
            if c < best[e]:
                best[e], back[e] = c, s
    cuts, e = [], m
    while e > 0:
        cuts.append((i0 + back[e], i0 + e - 1))
        e = back[e]
    return cuts[::-1]


# ---------- הדגשות ----------

GOOD_POS = {"NOUN": 1.0, "PROPN": 0.9, "VERB": 0.95, "ADJ": 1.0, "NUM": 0.8, "AUX": 0.35, "ADV": 0.35}
WEAK = {norm(w) for w in ("הייתי היית היינו הייתם היו יהיה תהיה מביא מופיע כתוב נקרא נראה אומר אמר אמרה אומרת מסביר מסבירה עושה עושים יש אין היה הייתה להיות יכול יכולה צריך צריכה רוצה הולך הולכים בא באה דבר דברים "
                          "זמן פעם פעמים אדם איש אנשים יום משהו מישהו אחד אחת כמה הרבה קצת מאוד עכשיו היום אז כבר בדיוק ממש פשוט בעצם אולי שני שתי "
                          "תעקבו עקבו שתפו שלחו תשתפו תעבירו כתבו תכתבו לייק אמרת אמרו חשב חשבו חושב חושבים חשבתם תחשבו אפשר אחר אחרת אחרים אחרות רגע זיכרונם זכרונם "
                          "נשאר נשארו נמצא קרה קורה אפילו יותר פחות שוב עוד הכל כולם כולנו לעשות להגיד לומר ראה רואה רואים ידע יודע יודעים מגלה מגיע נתן לקח ").split()}
WEAK_LEX = {norm(w) for w in "אמר חשב אפשר אחר רגע הלך בא עשה היה יכל צריך רצה ידע ראה נתן לקח מגלה גילה נשאר קרה הגיע שם יש אין זיכרון פעם הסביר מסביר עבר התחיל".split()}
POWER = {norm(w) for w in ("אור חושך כוח לב נשמה אמת אמונה אהבה שמחה גאולה משיח תורה מצווה נס ניצחון מלחמה שליחות תשובה תפילה ברכה קדושה חופש "
                           "חירות פחד תקווה שלום אחדות משפחה ילדים בית חיים עולם אלוקים השם הקדוש דווקא לעולם תמיד מוכן מסוגל תתחיל").split()}


def highlight(words, times, parse, glue, env=None, segs=None):
    """עד הדגשה אחת (מילה או צירוף קצר) בכל כתובית – רק מילות תוכן, ורק כשיש מה להדגיש."""
    n = len(words)
    ns = [norm(w) for w in words]
    toks = (parse or {}).get("tokens") or [None] * n
    loud = np.zeros(n)
    if env is not None and len(env):
        import speech
        v = []
        for a, b in times:
            s = env[int(a / speech.HOP): max(int(a / speech.HOP) + 1, int(b / speech.HOP))]
            v.append(float(np.percentile(s, 80)) if len(s) else -60)
        v = np.array(v)
        loud = np.clip((v - np.median(v)) / 6.0, -1, 1)
    score = np.zeros(n)
    for k in range(n):
        w, t = ns[k], toks[k]
        if not w or w in STOPN or w in WEAK or (w[1:] in WEAK and w[0] in "שוהבל"):
            continue
        lexn = norm((t or {}).get("lex") or "")
        if lexn in WEAK_LEX and w not in POWER:
            continue
        s = GOOD_POS.get(t["pos"], 0.15) if t else (0.6 if len(w) >= 4 else 0.2)
        core = w
        for pre in ("וה", "ש", "ה", "ב", "ל", "ו", "כ", "מ"):
            if w.startswith(pre) and w[len(pre):] in POWER:
                core = w[len(pre):]
        if core in POWER or (t and norm(t.get("lex") or "") in POWER):
            s += 0.55
        s += min(0.35, 0.05 * max(0, len(w) - 3))
        s += 0.35 * loud[k]
        score[k] = s
    mark = [0] * n
    fixed, k = [], 0                      # ביטויים קבועים מודגשים בשלמותם ("הקדוש ברוך הוא")
    pg = _phrase_glue(ns)
    while k < n - 1:
        j = k
        while j < n - 1 and pg[j] >= 9.9:
            j += 1
        if j > k:
            fixed.append((k, j))
        k = j + 1
    for a, b in segs or [(0, n - 1)]:
        idx = [k for k in range(a, b + 1) if score[k] >= 0.8]
        if not idx or b == a and score[a] < 1.15:
            continue
        # בסוף היחידה נמצאת בדרך כלל הנקודה
        k = max(idx, key=lambda q: score[q] + 0.28 * (q - a) / max(1, b - a))
        group = [k]
        phrase = next(((x, y) for x, y in fixed if x <= k <= y and x >= a and y <= b), None)
        span = phrase or next(((x, y) for x, y, _l in (parse or {}).get("ner", []) if x <= k <= y and y - x <= 2 and x >= a and y <= b), None)
        if span:
            group = list(range(span[0], span[1] + 1))
        elif k - 1 >= a and toks[k - 1] and toks[k - 1]["pos"] == "NUM" and glue[k - 1] >= 8:
            group.insert(0, k - 1)
        elif k + 1 <= b and k < len(glue) and glue[k] >= 9.4 and ns[k + 1] not in STOPN:
            group.append(k + 1)
        elif k - 1 >= a and glue[k - 1] >= 9.4 and ns[k - 1] not in STOPN and toks[k - 1] and toks[k - 1]["pos"] in ("NOUN", "PROPN"):
            group.insert(0, k - 1)
        for q in group:
            mark[q] = 1
    return mark


def mend(toks):
    """נקודה שנכנסה לתמלול רק בגלל הפסקה בצילום ("דם זה חום. ... וחיות") עוברת לסוף המשפט האמיתי: זה משפט אחד."""
    for k, t in enumerate(toks[:-1]):
        nx, after = toks[k + 1], toks[k + 2] if k + 2 < len(toks) else None
        w, n = t["t"], nx["t"].rstrip(".,")
        alone = nx["t"].endswith(".") or after is None or after["a"] - nx["b"] > HARD_PAUSE
        if (w.endswith(".") and not w.endswith("..") and nx["a"] - t["b"] > HARD_PAUSE and alone and n.startswith("ו") and len(bare(n)) >= 4
                and not nx["t"].endswith(("..", "?", "!")) and norm(n) not in STOPN | OPEN and norm(n[1:]) not in STOPN | OPEN | PRONS):
            t["t"], nx["t"] = w[:-1], n + "."


def sentences(toks_live, max_words=32):
    """חלוקה למשפטים לצורך הניתוח הדקדוקי."""
    out, cur = [], []
    for k, t in enumerate(toks_live):
        cur.append(k)
        nxt = toks_live[k + 1] if k + 1 < len(toks_live) else None
        gap = nxt["a"] - t["b"] if nxt else 9
        if (ends_sentence(t["t"]) and not is_cutoff(t["t"])) or nxt is None or gap > 2.6 or len(cur) >= max_words:
            out.append(cur)
            cur = []
    return out


def display_words(words):
    """הטקסט שמופיע על המסך."""
    n = len(words)
    res = []
    for k, w in enumerate(words):
        w = clean_caption_word(w, k == n - 1)
        res.append(re.sub(r"\s+", " ", w).strip() or bare(words[k]) or words[k])
    return res
