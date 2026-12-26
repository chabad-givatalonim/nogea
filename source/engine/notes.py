# -*- coding: utf-8 -*-
"""הערות לשיפור: המשתמש כותב מתי שנזכר, בוחר איפה התיקון יהיה, וכשצריך הכול יוצא בהודעה אחת. שום דבר לא נשלח מכאן לבד.

מי שמתקן:   python -X utf8 notes.py                        מה עוד לא טופל
            python -X utf8 notes.py done 3 "מה נעשה"       סימון שהערה 3 טופלה. התשובה מופיעה לידה במסך
            python -X utf8 notes.py done 3 web "מה נעשה"   טופלה רק באחד המקומות (app / web / skill)"""
import sys
import threading
import time
from urllib.parse import quote

from common import APP, DATA, ToolError, read_json, write_json

FILE = DATA / "notes.json"
WHERE = {"app": "המערכת במחשב", "web": "האתר", "skill": "הסקיל לצ'אט"}
HERE = "web" if sys.platform == "emscripten" else "app"          # אותו קוד רץ גם בתוך האתר
REPO = "chabad-givatalonim/nogea"
LOCK = threading.Lock()


def load():
    d = read_json(FILE) or {}
    return d if isinstance(d.get("items"), list) and d.get("next") else {"next": 1, "items": []}


def closed(x):
    return set(x["where"]) <= set(x.get("done") or [])


def state(d=None):
    """למסך: מה שמחכה, אחריו מה שנשלח, ובסוף מה שטופל. החדש למעלה."""
    rows = sorted((d or load())["items"], key=lambda x: (closed(x), bool(x.get("sent")), -x["n"]))
    return {"items": [dict(x, ok=closed(x)) for x in rows], "where": WHERE, "here": HERE}


def _text(t):
    t = str(t).strip()[:2000]
    if not t:
        raise ToolError("ההערה ריקה")
    return t


def _where(w):
    w = [k for k in WHERE if k in (w or [])]
    if not w:
        raise ToolError("צריך לבחור לפחות מקום אחד לתיקון")
    return w


def _find(d, n):
    x = next((x for x in d["items"] if x["n"] == n), None)
    if not x:
        raise ToolError("ההערה לא נמצאה")
    return x


def change(j):
    """פעולה אחת מהמסך: הוספה, תיקון, מחיקה, או שליחה של כל מה שמחכה."""
    out = {}
    with LOCK:
        d = load()
        if "add" in j:
            d["items"].append({"n": d["next"], "text": _text(j["add"]), "where": _where(j.get("where")), "at": int(time.time())})
            d["next"] += 1
        elif j.get("send"):
            rows = [x for x in d["items"] if not x.get("sent") and not closed(x)]
            if not rows:
                raise ToolError("אין הערות שמחכות")
            for x in rows:
                x["sent"] = int(time.time())
            out = pack(rows)
        else:
            x = _find(d, j["n"])
            if j.get("remove"):
                d["items"].remove(x)
            else:                                              # הערה שהשתנתה, או שמבקשים שוב: חוזרת לתור
                new = {"text": _text(j.get("text", x["text"])), "where": _where(j.get("where", x["where"]))}
                if j.get("again") or any(x[k] != v for k, v in new.items()):
                    x.update(new)
                    for k in ("sent", "done", "answer"):
                        x.pop(k, None)
        write_json(FILE, d, backup=True)
    return dict(state(d), **out)


def finish(n, places=None, answer=""):
    """מי שתיקן מסמן, והמשתמש רואה את זה ליד ההערה."""
    with LOCK:
        d = load()
        x = _find(d, n)
        x["done"] = [k for k in WHERE if k in (x.get("done") or []) or k in (places or x["where"])]
        if answer:
            x["answer"] = " · ".join(a for a in (x.get("answer"), str(answer).strip()) if a)
        write_json(FILE, d, backup=True)
    return x


def places(w):
    names = [WHERE[k] for k in w]
    return "רק " + names[0] if len(names) == 1 else "%s ו%s" % (", ".join(names[:-1]), names[-1])


def pack(rows):
    """ההודעה עצמה. היא מובנת גם לשיחה חדשה ב-Claude, שלא יודעת כלום."""
    used = {k for x in rows for k in x["where"]}
    t = ["%s לעורך הסרטונים \"נוגע בפרשה\". לתקן כל הערה רק במקום שכתוב לידה, לבדוק שזה עובד, ובסוף לכתוב לי בקצרה מה נעשה."
         % ("הערה אחת לשיפור" if len(rows) == 1 else "%d הערות לשיפור" % len(rows)), ""]
    t += ["%d. [%s] %s" % (x["n"], places(x["where"]), x["text"]) for x in sorted(rows, key=lambda x: x["n"])]
    t += ["", "איפה כל דבר נמצא:"]
    if "app" in used:
        t.append("- המערכת במחשב: %s" % (APP if HERE == "app" else "התיקייה מערכת\\app שבתוך claudecode, במחשב שלי"))
    if "skill" in used:
        t.append("- הסקיל לצ'אט: התיקייה ‎.claude\\skills\\nogea-video-edit שבתוך claudecode, במחשב שלי. בונים אותו עם make_skill.py ושולחים לי את הקובץ")
    if "web" in used:
        t.append("- האתר: המאגר %s ב-GitHub. קודם לקרוא את CLAUDE.md שבו" % REPO)
    if HERE == "app":
        t.append("אחרי כל תיקון: python -X utf8 notes.py done <מספר> \"מה נעשה\", בתיקייה של המערכת במחשב.")
    out = {"message": "\n".join(t)}
    if HERE == "web" and used == {"web"}:                      # רק האתר: נפתחת שיחה על המאגר, והכול כבר כתוב בה
        url = "https://claude.ai/code?repositories=%s&prompt=%s" % (quote(REPO, safe=""), quote(out["message"], safe=""))
        if len(url) < 7000:
            out["link"] = url
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["done"]:
        rest = a[2:]
        at = [rest.pop(0)] if rest and rest[0] in WHERE else None
        finish(int(a[1]), at, " ".join(rest))
    for one in state()["items"]:
        if not one["ok"]:
            left = [k for k in one["where"] if k not in (one.get("done") or [])]
            print("%d. [%s] %s%s" % (one["n"], places(left), one["text"], "" if one.get("sent") else "   (עוד לא נשלחה)"))
