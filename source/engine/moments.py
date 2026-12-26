# -*- coding: utf-8 -*-
"""רגעים לתמונות וסרטונים משלימים: איפה, מה רואים, ולאיזה רגע שייך כל קובץ שהמשתמש נותן."""
import re

import cuts
import knowledge
import people
import scenes
from hebrew import STOP, ends_sentence, norm, similar

MIN_LEN, MAX_LEN, FIRST = 1.8, 4.6, 1.5
CTA = {norm(w) for w in "תעקבו עקבו שתפו תשתפו תעבירו שלחו תשלחו כתבו תכתבו לייק עוקב עוקבים תגובות בתגובות הצטרפו תצטרפו תלחצו תייגו".split()}
CTA |= {"ו" + w for w in CTA}


def is_cta_word(w):
    return norm(w) in CTA

STOPN = {norm(w) for w in STOP}


def is_cta(words):
    return any(norm(w) in CTA for w in words[:5]) or any(norm(w) in ("לייק", "בתגובות") for w in words)


def live(doc):
    return [l for l in doc["lines"] if not l.get("cut") and l["words"]]


def closing(L):
    """מאיזו שורה מתחילה הפנייה לצופים בסוף ("שתפו עם חבר ש..."). מכאן והלאה אין תמונות: רואים את הדובר."""
    for i in range(int(len(L) * 0.62), len(L)):
        if is_cta([w["t"] for w in L[i]["words"]]):
            return i
    return len(L)


def span(doc, i, j=None, want=2.4):
    """טווח מקור לרגע: מתחיל בכתובית i ונמשך עד שהמשפט נגמר או עד אורך נוח לעין."""
    L = live(doc)
    a, k = L[i]["a"], i
    end = L[i]["b"] if j is None else L[j]["b"]
    k = i if j is None else j
    dur = sum(l["b"] - l["a"] for l in L[i: k + 1])
    while dur < want and k + 1 < len(L):
        last = L[k]["src"][-1]["t"] if L[k]["src"] else ""
        if ends_sentence(last) and dur >= 1.2:
            break
        nx = L[k + 1]
        if is_cta([w["t"] for w in nx["words"]]):
            break
        k += 1
        end = nx["b"]
        dur += nx["b"] - nx["a"]
    return a, end, k


def ideas_for(words, after=(), parsha=None):
    """הצעות לשורה אחת: [(ציון, רשומה)]. מושג תורני מהמאגר המדויק תמיד קודם; אחריו רגע מהחיים שהמילים שלו נאמרו."""
    out = []
    for k, _, _ in knowledge.find(words, parsha)[:2]:
        real = k[0] == "rebbe"
        out.append((k[2] + 0.5, {"scene": k[3], "prompt": knowledge.prompt_for(k), "kid": k[0], "src": "kb", "real": real}))
    for sc, sid in scenes.raised(" ".join(list(words) + list(after)), len(words))[:3]:
        s = scenes.BY_ID[sid]
        out.append((sc, {"scene": s[2], "prompt": scenes.prompt_for(s), "kid": sid, "src": "scene", "real": False}))
    return sorted(out, key=lambda x: -x[0])


def suggest(doc, segs, parsha=None):
    """בוחר רגעים לכל הסרטון: רק היכן שהתמונה מראה את מה שנאמר, ועם מספיק זמן על הפנים של הדובר."""
    L = live(doc)
    if not L:
        return []
    total = cuts.total(segs)
    want, end = how_many(total), cuts.logos_at(total, cuts.caption_times(doc["lines"], segs))
    cand = []
    for i, l in enumerate(L[:closing(L)]):
        ws = [w["t"] for w in l["words"]]
        if is_cta(ws) or cuts.to_out(segs, l["a"]) < FIRST:
            continue
        # ביטוי שנחתך בין שתי כתוביות של אותו משפט נחשב לשורה שבה הוא מתחיל
        last = l["src"][-1]["t"] if l.get("src") else ""
        after = [w["t"] for w in L[i + 1]["words"]] if i + 1 < len(L) and not ends_sentence(last) else []
        a, b, _ = span(doc, i)
        s, e = cuts.to_out(segs, a), min(cuts.to_out(segs, b), end)
        if e - s >= 1.0:
            cand += [dict(m, score=sc, a=a, b=b, s=s, e=min(e, s + MAX_LEN)) for sc, m in ideas_for(ws, after, parsha)]
    chosen = pick(cand, total, want)
    # מילה כללית מצדיקה תמונה רק כשכמעט אין הצעות טובות ממנה
    for c in sorted((c for c in chosen if c["score"] < 5), key=lambda c: c["score"]):
        if len(chosen) > max(2, want // 2):
            chosen.remove(c)
    return [{"a": round(c["a"], 3), "b": round(c["b"], 3), "scene": c["scene"], "prompt": c["prompt"], "kid": c["kid"], "src": c["src"],
             "real": c["real"], "file": None} for c in chosen]


def how_many(total):
    """כמה רגעים לסרטון באורך הזה: משהו משתנה על המסך כל חמש שניות בערך."""
    return max(2, min(9, int(round(total / 5.2))))


def pick(cand, total, want, pairs=False):
    """הצירוף הטוב ביותר לכל הסרטון: שנייה של פנים בין רגע לרגע, כל רעיון פעם אחת, ולפחות חצי מהזמן רואים את הדובר עצמו.
    pairs – שני משפטים צמודים יכולים לקבל שתי תמונות רצופות ("דם זה חום" / "צפרדע זה קור"), עד חמש שניות יחד."""
    def fits(got, c):
        if not got or c["s"] >= got[-1]["e"] + 1.0:
            return True
        return pairs and c["i"] == got[-1]["j"] + 1 and c["e"] - got[-1]["s"] <= 5.6 and (len(got) < 2 or got[-1]["i"] != got[-2]["j"] + 1)
    states = [(0.0, 0.0, ())]
    for c in cand:
        more = []
        for val, busy, got in states:
            if len(got) < want and all(q["kid"] != c["kid"] or c["kid"] is None for q in got) and fits(got, c) and busy + c["e"] - c["s"] <= 0.5 * total:
                more.append((val + c["score"] - 4.0, busy + c["e"] - c["s"], got + (c,)))
        states = sorted(states + more, key=lambda x: (-x[0], x[1]))[:300]
    return list(states[0][2])


def free_lines(doc, segs):
    """השורות שמותר לשים עליהן תמונה: אחרי ההבזק הראשון, לא פנייה לצופים, ולפני הלוגואים של הסיום. {מספר השורה: (התחלה, סוף)}"""
    L, total = live(doc), cuts.total(segs)
    end, out = cuts.logos_at(total, cuts.caption_times(doc["lines"], segs)), {}
    for i, l in enumerate(L[:closing(L)]):
        s, e = cuts.to_out(segs, l["a"]), min(cuts.to_out(segs, l["b"]), end)
        if s >= FIRST and e - s >= 0.6 and not is_cta([w["t"] for w in l["words"]]):
            out[i] = (s, e)
    return out


def from_plan(doc, segs, rows):
    """רגעים שנבחרו מתוך קריאת כל הסרטון (על ידי מודל שפה, או ידנית). כל שורה נבדקת לפי אותם כללים כמו ההצעות הרגילות.
    rows = [{"from": שורה ראשונה, "to": שורה אחרונה, "scene": עברית, "en": אנגלית, "motion", "kid", "score"}]"""
    L, free, total, cand = live(doc), free_lines(doc, segs), cuts.total(segs), []
    for r in rows:
        i, j = int(r["from"]), int(r.get("to", r["from"]))
        while j > i and (j not in free or free[j][1] - free[i][0] > MAX_LEN + 0.6 if i in free else True):
            j -= 1
        if i not in free or not str(r.get("en", "")).strip() or not str(r.get("scene", "")).strip():
            continue
        s, e = free[i][0], min(free[j][1], free[i][0] + MAX_LEN)
        if e - s >= 1.0:
            cand.append({"i": i, "j": j, "a": L[i]["a"], "b": L[j]["b"], "s": s, "e": e, "kid": r.get("kid"), "score": 4.5 + min(5.0, max(1.0, float(r.get("score") or 3))),
                         "row": {"scene": str(r["scene"]).strip()[:400], "en": str(r["en"]).strip()[:900], "motion": str(r.get("motion") or "").strip()[:400]}})
    cand.sort(key=lambda c: (c["s"], -c["score"]))
    return [dict(c["row"], a=round(c["a"], 3), b=round(c["b"], 3), prompt=prompt_from(c["row"]["en"], c["kid"]), kid=c["kid"], src="plan", real=False, file=None)
            for c in pick(cand, total, how_many(total) + 1, pairs=True)]


def placed(doc, segs, need_file=True):
    """הרגעים בזמן הסרטון הערוך, בלי חפיפות. [(item, start, end)]
    קודם מה שהמשתמש שם בעצמו, אחריו תמונות שהמערכת הכינה, ואחריהן רגעים שעוד ריקים. כל אחד נכנס למקום שנשאר פנוי, ולא מזיז את מה שלפניו."""
    total = cuts.total(segs)
    logos = cuts.logos_at(total, cuts.caption_times(doc["lines"], segs)) if doc.get("broll") else total
    items = [m for m in sorted(doc.get("broll", []), key=lambda m: m["a"]) if not m.get("off")]

    def when(m):
        s, e = cuts.to_out(segs, m["a"] + 0.001), cuts.to_out(segs, m["b"] - 0.001)
        if e - s < 0.35:           # המשפט הזה הוצא מהסרטון
            return None
        s = max(0.0, s - 0.04)
        if m.get("len"):
            e = s + m["len"]
        elif e - s < MIN_LEN:
            e = s + MIN_LEN
        elif e - s > MAX_LEN:
            e = s + MAX_LEN
        e = min(e, total)
        if not m.get("user") and e > logos:       # הלוגואים של הסיום עולים על הפנים של הדובר, לא על תמונה
            if logos - s >= 0.7:
                e = logos
            elif not m.get("own"):
                return None
        # ההבזק הראשון של הסרטון הוא הפנים של הדובר
        if s < 0.8 and not m.get("user"):
            s = 0.8
        return s, e

    def fit(rows, fixed):
        out = []
        for m in rows:
            t = when(m)
            if not t:
                continue
            s, e = t
            for _, s2, e2 in fixed:
                if s2 - 0.01 <= s < e2:
                    s = e2
                elif s < s2 < e:
                    e = s2
            if out and s < out[-1][2]:
                if out[-1][2] - s < 0.8 and s - out[-1][1] >= 1.0:
                    out[-1] = (out[-1][0], out[-1][1], s)
                else:
                    s = out[-1][2]
            if e - s >= 0.7:
                out.append((m, s, e))
        return sorted(fixed + out, key=lambda x: x[1])
    full = [m for m in items if m.get("file")]
    mine = [m for m in full if m.get("user") or m.get("own")]
    out = fit([m for m in full if m not in mine], fit(mine, []))
    for i in range(len(out) - 1):                                     # בלי הבזק של פנים בין שתי תמונות צמודות
        if 0 < out[i + 1][1] - out[i][2] < 0.6:
            out[i] = (out[i][0], out[i][1], out[i + 1][1])
    if not need_file:
        out = fit([m for m in items if not m.get("file")], out)
    return [(m, round(s, 3), round(e, 3)) for m, s, e in out]


# ---------- שיבוץ קבצים ----------

def numbers(items):
    """המספר שמוצג ליד כל רגע. אחרי שהתיאורים הועתקו המספרים קבועים, ורגע חדש ממשיך אותם (כמו במסך)."""
    top, out = max([m.get("num") or 0 for m in items] or [0]), []
    for i, m in enumerate(items):
        if not m.get("num") and top:
            top += 1
        out.append(m.get("num") or top or i + 1)
    return out


def prompt_from(scene, kid=None):
    """הנחיה ליצירת תמונה מתיאור שהמשתמש כתב בעצמו, עם כללי הדיוק של המושג."""
    if not scene:
        return ""
    k = knowledge.BY_ID.get(kid)
    return "%s. %s%s" % (people.dress(scene).rstrip(". "), ("Accuracy: %s. " % k[5]) if k else "", knowledge.STYLE if k else scenes.STYLE)


def prompt_of(m):
    """ההנחיה של רגע קיים, לפי הכללים וההגדרות של עכשיו."""
    k, s = knowledge.BY_ID.get(m.get("kid")), scenes.BY_ID.get(m.get("kid"))
    if m.get("real"):
        return ""
    if not m.get("en"):
        if k and m.get("scene") == k[3]:
            return knowledge.prompt_for(k)
        if s and m.get("scene") == s[2]:
            return scenes.prompt_for(s)
    return prompt_from(m.get("en") or m.get("scene"), m.get("kid"))


def _words(s):
    return [w for w in re.split(r"[^\wא-ת]+", s.lower()) if w]


def number_in(name):
    """מספר סידורי בשם הקובץ: '3.mp4', 'תמונה 2.png', '04_menorah.jpg' – לא תאריך או מזהה ארוך."""
    m = re.match(r"^\s*(\d{1,2})(?!\d)", name) or re.search(r"(?:^|[\s_\-(])(\d{1,2})\)?\s*$", name) or re.search(r"(?:תמונה|סרטון|רגע|image|img|video|scene)[\s_\-]*(\d{1,2})(?!\d)", name, re.I)
    return int(m.group(1)) if m else None


def match_score(name, m, line_text):
    ws = [w for w in _words(name) if len(w) >= 3 and not w.isdigit()]
    if not ws:
        return 0.0
    he = [norm(w) for w in _words(m.get("scene", "") + " " + line_text) if norm(w) not in STOPN and len(w) >= 3]
    en = set(w for w in _words(m.get("prompt", "")) if len(w) >= 4)
    s = 0.0
    for w in ws:
        if re.search("[א-ת]", w):
            b = max([similar(norm(w), h) for h in he] or [0])
            s += b if b >= 0.8 else 0
        elif len(w) >= 4 and w in en:
            s += 0.8
    if m.get("kid") and any(k[0] == m["kid"] for k, _, _ in knowledge.find(ws)) or any(k == m.get("kid") for _, k in scenes.raised(" ".join(ws))):
        s += 1.0
    return s / (len(ws) ** 0.5)


def assign(items, files, line_text, taken=lambda m: m.get("file")):
    """files = [(מזהה, שם, זמן יצירה)] -> {מזהה קובץ: אינדקס רגע}. לפי מספר בשם, אחר כך מילים בשם, ולבסוף לפי הסדר (קודם ברגעים הריקים).
    taken = האם הרגע תפוס. תמונה שהמערכת יצרה והמשתמש עוד לא אישר מפנה את מקומה לקובץ שלו."""
    order = list(range(len(items)))
    free = [i for i in order if not taken(items[i]) and not items[i].get("off")]
    left, res = list(files), {}
    nums = {f[0]: number_in(re.sub(r"\.\w+$", "", f[1])) for f in files}
    given = [n for n in nums.values() if n]
    place = {n: i for i, n in enumerate(numbers(items))}
    if given and len(set(given)) == len(given) and max(given) <= max([0] + list(place)):
        for f in list(left):
            i = place.get(nums[f[0]])
            if i in free:
                res[f[0]] = i
                free.remove(i)
                left.remove(f)
    pairs = sorted(((match_score(f[1], items[i], line_text(items[i])), f[0], i) for f in left for i in free), key=lambda p: -p[0])
    for s, fid, i in pairs:
        if s < 0.6 or fid in res or i not in free:
            continue
        res[fid] = i
        free.remove(i)
        left = [f for f in left if f[0] != fid]
    free.sort(key=lambda i: (bool(items[i].get("file")), i))
    for f in sorted(left, key=lambda f: (nums[f[0]] or 999, f[2])):
        if not free:
            break
        res[f[0]] = free.pop(0)
    return res
