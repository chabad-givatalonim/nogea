# -*- coding: utf-8 -*-
"""כל פעולות העריכה על המסמך. טקסט שתוקן מיושר מחדש לזמנים של המילים המקוריות – בלי לתמלל שוב."""
import re

import speech
from hebrew import norm, similar


def tokenise(text):
    text = re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", text or "")
    return [w for w in re.split(r"\s+", text.replace("\u00a0", " ")) if w][:60]


def align(A, B):
    """יישור שתי רשימות מילים. מחזיר קבוצות [(a0, a1, b0, b1)] שמכסות את שתיהן לפי הסדר."""
    n, m = len(A), len(B)
    na, nb = [norm(x) or x for x in A], [norm(x) or x for x in B]
    INF = 1e9
    D = [[INF] * (m + 1) for _ in range(n + 1)]
    K = [[0] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and D[i - 1][j] + 0.62 < D[i][j]:
                D[i][j], K[i][j] = D[i - 1][j] + 0.62, 1
            if j and D[i][j - 1] + 0.62 < D[i][j]:
                D[i][j], K[i][j] = D[i][j - 1] + 0.62, 2
            if i and j:
                s = similar(na[i - 1], nb[j - 1])
                c = D[i - 1][j - 1] + (0.0 if s >= 0.999 else 0.12 + 1.0 * (1 - s))
                if c <= D[i][j]:
                    D[i][j], K[i][j] = c, 0
    pairs, i, j = [], n, m
    while i or j:
        k = K[i][j]
        if k == 0:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif k == 1:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    groups, pi, pj = [], 0, 0
    for i, j in pairs + [(n, m)]:
        if i > pi or j > pj:
            groups.append((pi, i, pj, j))
        if i < n and j < m:
            groups.append((i, i + 1, j, j + 1))
        pi, pj = i + 1, j + 1
    # מילה שנוספה או נמחקה ליד מילה שהשתנתה: "בית שלו" -> "ביתו" הם תיקון אחד
    out = []
    for g in groups:
        if out:
            p = out[-1]
            one_sided = (g[0] == g[1]) != (g[2] == g[3]) or (p[0] == p[1]) != (p[2] == p[3])
            changed_p = [norm(x) for x in A[p[0]:p[1]]] != [norm(x) for x in B[p[2]:p[3]]]
            changed_g = [norm(x) for x in A[g[0]:g[1]]] != [norm(x) for x in B[g[2]:g[3]]]
            if one_sided and changed_p and changed_g:
                out[-1] = (p[0], g[1], p[2], g[3])
                continue
        out.append(g)
    return out


def _spread(tokens, a, b):
    w = [max(1.5, len(norm(t))) for t in tokens]
    tot, acc, out = sum(w), 0.0, []
    for x in w:
        out.append((round(a + (b - a) * acc / tot, 3), round(a + (b - a) * (acc + x) / tot, 3)))
        acc += x
    return out


def retime(src, tokens, prev=None, a=None, b=None):
    """בונה מילים לכתובית מהטקסט של המשתמש, עם זמנים מהמילים המקוריות (src)."""
    if not tokens:
        return []
    a = src[0]["a"] if a is None and src else (a or 0.0)
    b = src[-1]["b"] if b is None and src else (b or a + 0.5)
    words = [None] * len(tokens)
    if not src:
        for k, (x, y) in enumerate(_spread(tokens, a, b)):
            words[k] = {"t": tokens[k], "a": x, "b": y, "h": 0, "u": 1}
    else:
        for i0, i1, j0, j1 in align([w["t"] for w in src], tokens):
            if j0 == j1:
                continue
            S, T = src[i0:i1], tokens[j0:j1]
            if S:
                spans = _spread(T, S[0]["a"], S[-1]["b"]) if len(S) != len(T) else [(w["a"], w["b"]) for w in S]
            else:
                # מילה שנוספה: לוקחים חלק מהזמן של השכנה
                left = src[i0 - 1] if i0 else None
                right = src[i0] if i0 < len(src) else None
                if left and right and right["a"] - left["b"] > 0.12:
                    x, y = left["b"], right["a"]
                elif left:
                    x, y = left["b"] - 0.35 * (left["b"] - left["a"]), left["b"]
                else:
                    x, y = right["a"], right["a"] + 0.35 * (right["b"] - right["a"])
                spans = _spread(T, x, y)
            orig = " ".join(w["t"] for w in S)
            same = [norm(w["t"]) for w in S] == [norm(t) for t in T]
            for k, t in enumerate(T):
                w = {"t": t, "a": spans[k][0], "b": spans[k][1], "h": 0}
                if len(S) == len(T):
                    w["p"] = S[k].get("p", 1)
                    if norm(S[k]["t"]) == norm(t):
                        for q in ("alts", "g", "sus", "raw"):
                            if S[k].get(q):
                                w[q] = S[k][q]
                    else:
                        w.update(o=S[k]["t"], om=1, u=1)
                elif not same:
                    w["u"] = 1
                    if k == 0 and orig:
                        w.update(o=orig, om=len(T))
                words[j0 + k] = w
        t0 = a
        for w in words:
            w["a"] = round(max(t0, min(w["a"], b)), 3)
            w["b"] = round(max(w["a"] + 0.02, min(w["b"], b)), 3)
            t0 = w["a"]
    if prev:
        for i0, i1, j0, j1 in align([w["t"] for w in prev], tokens):
            P = prev[i0:i1]
            if not P or j0 == j1:
                continue
            for k in range(j0, j1):
                q = P[min(k - j0, len(P) - 1)]
                if q.get("h") or q.get("hs") and norm(q["t"]) != norm(tokens[k]):
                    words[k]["h"] = 1
                elif q.get("hs"):                   # עדיין בספק: ההדגשה ממשיכה לחכות
                    words[k]["hs"] = 1
                if q.get("ok") and norm(q["t"]) == norm(tokens[k]):
                    words[k]["ok"] = 1
    return words


def text_of(line):
    return " ".join(w["t"] for w in line["words"])


def _find(doc, lid):
    for k, l in enumerate(doc["lines"]):
        if l["id"] == lid:
            return k
    raise KeyError("line %s" % lid)


def _new_id(doc):
    doc["next"] = doc.get("next", 1) + 1
    return "L%d" % doc["next"]


def set_text(doc, lid, text):
    l = doc["lines"][_find(doc, lid)]
    tokens = tokenise(text)
    if [w["t"] for w in l["words"]] == tokens:
        return False
    l["words"] = retime(l["src"], tokens, l["words"], l["a"], l["b"])
    return True


def split(doc, lid, before, after, env=None, nid=None):
    """Enter: מה שלפני הסמן נשאר, מה שאחריו הופך לכתובית חדשה."""
    k = _find(doc, lid)
    l = doc["lines"][k]
    t1, t2 = tokenise(before), tokenise(after)
    if not t1 or not t2:
        set_text(doc, lid, " ".join(t1 + t2))
        return None
    ws = retime(l["src"], t1 + t2, l["words"], l["a"], l["b"])
    n = len(t1)
    x, y = ws[n - 1]["b"], ws[n]["a"]
    if y - x < 0.03:
        t = (x + y) / 2
        if env is not None:
            t = speech.quietest(env, max(ws[n - 1]["a"] + 0.02, t - 0.07), min(ws[n]["b"] - 0.02, t + 0.07))
        x = y = round(t, 3)
        ws[n - 1]["b"], ws[n]["a"] = x, y
    calm = env is not None and x == y                # הנקודה הזאת כבר נבחרה כשקטה ביותר, ואין לחפש שוב לידה
    mid = (x + y) / 2
    if not nid or not re.match(r"^L\w{1,40}$", nid) or any(q["id"] == nid for q in doc["lines"]):
        nid = _new_id(doc)
    new = {"id": nid, "a": y, "b": l["b"], "cut": l.get("cut", False), "why": l.get("why"),
           "words": ws[n:], "src": [w for w in l["src"] if (w["a"] + w["b"]) / 2 >= mid], "qa": calm, "qb": l.get("qb", False)}
    l.update(b=x, words=ws[:n], src=[w for w in l["src"] if (w["a"] + w["b"]) / 2 < mid], qb=calm)
    doc["lines"].insert(k + 1, new)
    return new["id"]


def merge(doc, lid):
    """Backspace בתחילת שורה: מתחברת לשורה הקודמת שבסרטון."""
    k = _find(doc, lid)
    l = doc["lines"][k]
    p = next((q for q in range(k - 1, -1, -1) if not doc["lines"][q].get("cut")), None)
    if p is None or l.get("cut"):
        return None
    prev = doc["lines"][p]
    joint = len(prev["words"])
    prev["words"] += l["words"]
    prev["src"] += l["src"]
    prev["b"] = max(prev["b"], l["b"])
    prev["qb"] = l.get("qb", False)
    del doc["lines"][k]
    return prev["id"], joint


def set_cut(doc, lid, on):
    l = doc["lines"][_find(doc, lid)]
    if on:
        l["cut"], l["why"] = True, "user"
    else:
        l["cut"] = False
        l["kept"] = True
        l.pop("doubt", None)
    return True


def set_highlight(doc, lid, k, on=None):
    l = doc["lines"][_find(doc, lid)]
    w = l["words"][k]
    w.pop("hs", None)
    w["h"] = int(not w.get("h")) if on is None else int(bool(on))
    return True


def confirm_word(doc, lid, k):
    """המשתמש אישר שמילה שסומנה כספק נכונה."""
    w = doc["lines"][_find(doc, lid)]["words"][k]
    w["ok"] = 1
    if w.pop("hs", 0):
        w["h"] = 1
    return True


def corrections(doc):
    """כל תיקוני המילים במסמך: [(שגוי, נכון, מילה לפני, מילה אחרי)]."""
    out = []
    for l in doc["lines"]:
        ws = l["words"]
        k = 0
        while k < len(ws):
            w = ws[k]
            m = w.get("om", 0)
            if w.get("o") and m:
                right = " ".join(x["t"] for x in ws[k:k + m])
                if [norm(x) for x in w["o"].split()] != [norm(x) for x in right.split()]:
                    out.append((w["o"], right, ws[k - 1]["t"] if k else "", ws[k + m]["t"] if k + m < len(ws) else ""))
                k += m
            else:
                k += 1
    return out
