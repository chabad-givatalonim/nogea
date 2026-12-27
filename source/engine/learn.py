# -*- coding: utf-8 -*-
"""המילון שלי: תיקוני מילים שנלמדים מהסרטונים ומוחלים על הבאים.
התיקונים נשמרים לפי סרטון, כך שתמיד נלמד הנוסח הסופי ולא מצב ביניים של הקלדה."""
import threading

from common import KIT, SHARED, read_json, write_json
from hebrew import PREFIX, STOP, bare, norm

PATH = SHARED / "dictionary.json"
_lock = threading.RLock()
_STOP = {norm(w) for w in STOP}

# נוסח אחיד לשמות שהתמלול נוטה לכתוב בלי גרשיים
SEED = [["רשי", 'רש"י'], ["רמבם", 'רמב"ם'], ["רמבן", 'רמב"ן'], ["חבד", 'חב"ד'], ["הבעשט", 'הבעש"ט'], ["תנך", 'תנ"ך'], ["חזל", 'חז"ל'], ["הקבה", 'הקב"ה'],
        ["צהל", 'צה"ל'], ["שליטא", 'שליט"א'], ["זצל", 'זצ"ל'], ["רמח", 'רמ"ח'], ["שסה", 'שס"ה'], ["תריג", 'תרי"ג'], ["אדמור", 'אדמו"ר'],
        ["ריבונו", "ריבונו"], ["מליובביץ", "מליובאוויטש"], ["ליובביץ", "ליובאוויטש"]]


def file():
    """המילון. בצ'אט, עד התיקון הראשון: זה שנארז בתוך הסקיל."""
    return PATH if PATH.exists() or not (KIT / PATH.name).exists() else KIT / PATH.name


def _load():
    d = read_json(file(), {}) or {}
    d.setdefault("projects", {})
    d.setdefault("removed", [])
    d.setdefault("manual", [])
    d.setdefault("known", {})
    return d


_mine = (None, frozenset())


def mine():
    """מילים שהמשתמש אישר ("נכון") או כתב בעצמו: הן קיימות, גם אם אינן באוצר המילים."""
    global _mine
    try:
        f = file()
        stamp = str(f), f.stat().st_mtime_ns
    except OSError:
        return frozenset()
    if _mine[0] != stamp:
        d = _load()
        rows = [r for v in d["projects"].values() for r in v] + d["manual"]
        _mine = (stamp, frozenset([n for v in d["known"].values() for n in v] + [norm(x) for r in rows for x in r["right"].split()]))
    return _mine[1]


def _key(s):
    return " ".join(norm(x) for x in s.split())


def update_project(pid, pairs, ok=()):
    """מחליף את רשימת התיקונים (והמילים שאושרו) של סרטון אחד במצב העדכני שלה."""
    rows, ok = [], sorted({norm(w) for w in ok if norm(w)})
    for wrong, right, left, after in pairs:
        w, r = bare(wrong), " ".join(bare(x) for x in right.split())
        if not w or not r or _key(w) == _key(r) or len(w.split()) > 4 or len(r.split()) > 4:
            continue
        rows.append({"wrong": w, "right": r, "left": norm(left), "after": norm(after)})
    with _lock:
        d = _load()
        if d["known"].get(pid, []) != ok:
            d["known"][pid] = ok
            if not ok:
                del d["known"][pid]
            write_json(PATH, d, backup=True)
        old = d["projects"].get(pid, [])
        # תיקון חדש של מילה שנמחקה פעם מהמילון: המשתמש התכוון אליו, אז לומדים אותו שוב
        fresh = {_key(r["wrong"]) for r in rows if r not in old}
        if any(_key(x) in fresh for x in d["removed"]):
            d["removed"] = [x for x in d["removed"] if _key(x) not in fresh]
            old = None
        if old != rows:
            if rows:
                d["projects"][pid] = rows
            else:
                d["projects"].pop(pid, None)
            write_json(PATH, d, backup=True)


def entries():
    """הרשימה המאוחדת: [{wrong, right, count, ctx}] – האחרון קובע אם יש סתירה."""
    with _lock:
        d = _load()
    removed = {_key(x) for x in d["removed"]}
    out = {}
    for wrong, right in SEED:
        if wrong != right and _key(wrong) not in removed:
            out[_key(wrong)] = {"wrong": wrong, "right": right, "count": 9, "ctx": [], "seed": True}
    rows = [r for pid in d["projects"] for r in d["projects"][pid]] + d["manual"]
    for r in rows:
        k = _key(r["wrong"])
        if k in removed:
            continue
        e = out.get(k)
        if not e or e.get("seed") or _key(e["right"]) != _key(r["right"]):
            e = out[k] = {"wrong": r["wrong"], "right": r["right"], "count": 0, "ctx": []}
        e["count"] += 1
        e["ctx"].append([r.get("left", ""), r.get("after", "")])
    return out


def listing():
    return [{"wrong": e["wrong"], "right": e["right"], "count": e["count"]} for e in entries().values() if not e.get("seed")]


def remove(wrong):
    with _lock:
        d = _load()
        if _key(wrong) not in {_key(x) for x in d["removed"]}:
            d["removed"].append(wrong)
        d["manual"] = [m for m in d["manual"] if _key(m["wrong"]) != _key(wrong)]
        write_json(PATH, d, backup=True)


def add(wrong, right):
    with _lock:
        d = _load()
        d["removed"] = [x for x in d["removed"] if _key(x) != _key(wrong)]
        d["manual"].append({"wrong": bare(wrong), "right": right.strip(), "left": "", "after": "", "manual": True})
        write_json(PATH, d, backup=True)


def _punct_like(old_last, new):
    """שומר על הפיסוק של המילה המקורית."""
    core = bare(old_last)
    i = old_last.find(core) if core else 0
    return new + (old_last[i + len(core):] if core else "")


def _only_prefix(e, heard):
    """התיקון הוא אות שימוש שחסרה ("עוד" ל"לעוד"), או שהמילה שנשמעה כבר כתובה בו: אין מה לתקן, ו"לעוד" לא הופך ל"ללעוד"."""
    w, r = norm(e["wrong"].split()[0]), [norm(x) for x in e["right"].split()]
    return heard in r or (r[0] != w and r[0].endswith(w) and all(x in PREFIX for x in r[0][:-len(w)]))


def apply(toks, common=None):
    """מחיל את המילון על מילים חדשות. מחזיר (מילים, רשימת הצעות {index: הצעה}).
    מתקן לבד כשזה בטוח: המילה השגויה אינה מילה רגילה, או שההקשר זהה. אחרת – רק מציע,
    כדי ששינוי ניסוח ("לא" ל"אל") לא יתחיל להחליף מילים נכונות בסרטונים הבאים."""
    common = common or (lambda w: False)
    E = entries()
    with _lock:
        gone = {_key(x) for x in _load()["removed"]}          # גם צורה שנשמעה עם אות שימוש והמשתמש ביטל את התיקון שלה
    by_len = sorted({len(k.split()) for k in E}, reverse=True)
    out, tips, i, n = [], {}, 0, len(toks)
    while i < n:
        hit = None
        for L in by_len:
            if i + L > n:
                continue
            ns = [norm(t["t"]) for t in toks[i:i + L]]
            pre = ""
            e = E.get(" ".join(ns))
            if not e and " ".join(ns) not in gone:
                # גם עם אות שימוש: "ורשי", "שרשי"
                for c in (1, 2):
                    if len(ns[0]) - c >= 3 and all(x in PREFIX for x in ns[0][:c]):
                        e = E.get(" ".join([ns[0][c:]] + ns[1:]))
                        if e and _only_prefix(e, ns[0]):
                            e = None
                        if e:
                            pre = ns[0][:c]
                            break
            if e:
                hit = (L, e, pre)
                break
        if not hit:
            out.append(dict(toks[i]))
            i += 1
            continue
        L, e, pre = hit
        left = norm(toks[i - 1]["t"]) if i else ""
        after = norm(toks[i + L]["t"]) if i + L < n else ""
        ctx = any((a == left and b == after) or any(x and x == y and x not in _STOP for x, y in ((a, left), (b, after))) for a, b in e["ctx"])
        safe = e.get("seed") or ctx or not common(e["wrong"])
        T = toks[i:i + L]
        if not safe:
            tips[len(out)] = pre + e["right"]
            out += [dict(t) for t in T]
            i += L
            continue
        right = (pre + e["right"]).split()
        while len(right) > 1 and out and norm(right[0]) == norm(out[-1]["t"]):          # המילה שהתיקון מוסיף כבר נשמעה הפעם
            del right[0]
        while len(right) > 1 and norm(right[-1]) == after:
            del right[-1]
        a, b = T[0]["a"], T[-1]["b"]
        w = [max(1.5, len(norm(x))) for x in right]
        acc = 0.0
        for k, r in enumerate(right):
            t = dict(T[min(k, L - 1)])
            t.update(t=_punct_like(T[-1]["t"], r) if k == len(right) - 1 else r,
                     a=round(a + (b - a) * acc / sum(w), 3), b=round(a + (b - a) * (acc + w[k]) / sum(w), 3), learned=True)
            t.pop("alt", None)
            acc += w[k]
            out.append(t)
        i += L
    return out, tips
