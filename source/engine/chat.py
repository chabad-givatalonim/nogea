# -*- coding: utf-8 -*-
"""עריכת סרטון מתוך שיחה, בלי החלון. אותו מנוע ואותם כללים; את ההחלטות של העורך מקבל מי שמריץ את הפקודות.
כל העריכה נמצאת בקובץ טקסט אחד, edit.txt: כתוביות, תמונות, מנגינה, שער ותיאורים. משנים אותו ומריצים save.

python chat.py check | open <סרטון> | save | hear | pics | clips | tunes | cover | brand | render | look | approve | undo | list | use | clean"""
import argparse
import difflib
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
SYS = APP.parent
HOME = (SYS / "ffmpeg").exists() and (SYS / "models").exists()          # המערכת המותקנת, ולא העותק שמגיע עם הסקיל
if not os.environ.get("NOGEA_DATA"):
    # תיקיית עבודה משלנו: החלון של המערכת יכול להיות פתוח באותו זמן, ואף אחד לא דורס את השני
    _base = SYS / "data" / "chat" if HOME else Path(os.environ.get("NOGEA_HOME") or Path.cwd() / "nogea-work")
    os.environ["NOGEA_DATA"] = str(_base)
    os.environ.setdefault("NOGEA_RAW", str(_base / "raw"))
    if HOME:
        os.environ.setdefault("NOGEA_SHARED", str(SYS / "data"))
    else:
        os.environ.setdefault("NOGEA_MODELS", str(_base / "models"))
        os.environ.setdefault("NOGEA_OUT", str(_base / "ready"))
        os.environ.setdefault("NOGEA_MUSIC", str(_base / "tunes"))
sys.path.insert(0, str(APP))
if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

import common  # noqa: E402


def _log(*parts):
    """הפירוט הטכני הולך לקובץ, ולא לשיחה."""
    try:
        with open(common.DATA / "log.txt", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(p) for p in parts) + "\n")
    except OSError:
        pass


common.log = _log
import numpy as np  # noqa: E402

import brand  # noqa: E402
import captions  # noqa: E402
import cuts  # noqa: E402
import drive  # noqa: E402
import edits  # noqa: E402
import engine  # noqa: E402
import knowledge  # noqa: E402
import media  # noqa: E402
import moments  # noqa: E402
import music  # noqa: E402
import net  # noqa: E402
import people  # noqa: E402
import pictures  # noqa: E402
import project  # noqa: E402
import scenes  # noqa: E402
import services  # noqa: E402
import texts  # noqa: E402
from common import DATA, SHARED, ToolError, cv2, read_json, settings, write_json  # noqa: E402

FILE = "edit.txt"
WHY = dict(cuts.WHY, user="הוצא בעריכה")
WHERE = DATA / "current.json"
KEYS = {"אינסטגרם": "instagram", "טיקטוק": "tiktok", "יוטיוב": "youtube", "וואטסאפ": "whatsapp"}
HIDDEN = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")

# מה שנלמד מהעריכה (מילים, תמונות) נשמר לסרטונים הבאים רק אחרי שהמשתמש אמר שהסרטון טוב
_learn, _shelf = project.Project.learn, project.Project.store_library
project.Project.learn = project.Project.store_library = lambda self: None


def say(*a):
    print(*a, flush=True)


# ---------- הסרטון הנוכחי ----------
def current(pid=None):
    pid = pid or (read_json(WHERE, {}) or {}).get("pid")
    p = project.get(pid) if pid else None
    if p is None:
        raise ToolError("עוד לא נפתח כאן סרטון. מתחילים עם: open \"<הקובץ>\"")
    return p


def ready(p):
    if not p.has_doc():
        raise ToolError("העיבוד של הסרטון לא הסתיים. להריץ שוב open עם אותו קובץ: ממשיכים מאותה נקודה")
    return p


class Busy:
    """רק פקודה אחת משנה את הסרטון בכל רגע. המתנה לתמונות מפנה את המקום לפקודה אחרת."""
    def __init__(self, p, quiet=False):
        self.p, self.f, self.quiet = p, None, quiet
        self.stop = p.dir / ".stop"

    def _try(self):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def __enter__(self):
        self.f = open(self.p.dir / ".lock", "a+b")
        t0 = time.time()
        while not self._try():
            if not self.stop.exists():
                self.stop.touch()
                say("(פקודה אחרת עובדת על הסרטון הזה. מחכה שתסיים את הצעד הנוכחי)")
            if time.time() - t0 > 240:
                raise ToolError("פקודה אחרת עדיין עובדת על הסרטון הזה. לחכות שתסיים")
            time.sleep(0.5)
        self.stop.unlink(missing_ok=True)
        self.p._doc = self.p._pics = None                # אולי השתנה בינתיים על ידי הפקודה הקודמת
        self.p.state = read_json(self.p.dir / "project.json", self.p.state) or self.p.state
        return self

    def asked(self):
        return self.stop.exists()

    def __exit__(self, *a):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self.f.close()


# ---------- קובץ העריכה ----------
def star(words):
    """המילים עם כוכביות סביב מה שמודגש. הפיסוק שאחרי המילה נשאר מחוץ לכוכביות."""
    H, out = [bool(w.get("h") or w.get("hs")) for w in words] + [False], []
    for k, w in enumerate(words):
        t = w["t"]
        if H[k] and not H[k + 1]:
            core = t.rstrip(".,?!:;…") or t
            t = core + "*" + t[len(core):]
        out.append(("*" if H[k] and not (k and H[k - 1]) else "") + t)
    return " ".join(out)


def unstar(text, where=""):
    """[(מילה, האם מודגשת)]"""
    if text.count("*") % 2:
        raise ToolError("כוכבית שלא נסגרה%s: %s" % (" ב-" + where if where else "", text))
    on, plain, marks = False, [], []
    for c in text.replace("\u00a0", " "):
        if c == "*":
            on = not on
        else:
            plain.append(c)
            marks.append(on and not c.isspace())
    s = "".join(plain)
    return [(m.group(), any(marks[m.start():m.end()])) for m in re.finditer(r"\S+", s)]


def plain(pairs):
    return " ".join(w for w, _ in pairs)


def unsure(l):
    """המילים שהתמלול לא בטוח בהן, עם מה שעוד נשמע שם."""
    return ["%s%s" % (w["t"].strip(".,?!"), " (אולי %s)" % " / ".join(w["alts"]) if w.get("alts") else "") for w in l["words"] if w.get("sus") and not w.get("ok") and not w.get("u")]


def lines_of(p, m):
    """השורות שהרגע הזה מכסה."""
    return [l["id"] for l in moments.live(p.doc()) if l["a"] < m["b"] - 0.02 and l["b"] > m["a"] + 0.02]


def mine(m):
    """רגע שנבחר כאן (או שכבר יש בו קובץ), להבדיל מהצעה כללית של המערכת."""
    return bool(m.get("file") or m.get("src") in ("plan", "user") or m.get("user"))


def about(n):
    return "כדקה" if round(n) <= 1 else "כ-%d דקות" % round(n)


def tell_pic(p, m):
    """מצב התמונה של הרגע הזה, במילים."""
    f, j = p.files().get(m.get("file") or ""), p.pics()["jobs"].get(m["id"]) or {}
    redo = ", תוחלף בחדשה" if j.get("st") in ("wait", "asked") else ""
    if f:
        return ("קטע מוכן" if f["kind"] == "video" else "תמונה מוכנה") + (redo or ("" if not f.get("ai") or f.get("ok") == "user" else ", מחכה למבט"))
    if j.get("st") == "fail":
        return "לא הצליחה: " + ", ".join(j.get("why") or ["?"])
    if j.get("st") == "asked":
        return "בתור, לפי המתנדבים עוד %s" % about((j.get("left") or 60) / 60)
    return "עוד לא הוכנה"


def write_file(p, held=()):
    """held = רגעים שלא נכנסו, עם הסיבה: הם נשארים כתובים בקובץ, כדי שיהיה קל לתקן אותם."""
    d, segs = p.doc(), p.segs()
    at = {i: (a, b) for i, a, b in cuts.caption_times(d["lines"], segs)}
    out = ["// %s | %.1f שניות | %s | הסרטון: %s" % (p.name, cuts.total(segs), "פרשה: " + p.state["parsha"] if p.state.get("parsha") else "בלי פרשה", p.id),
           "// אחרי כל שינוי: save. מה שאחרי // הוא הערה בלבד.",
           "", "[כתוביות]", "// שורה = כתובית. *מילה* = הדגשה. מקף לפני המספר = מחוץ לסרטון. פיצול: ממשיכים בשורה חדשה בלי מספר (עם מקף אם החלק הזה יוצא). חיבור: L4+L5 והטקסט המלא."]
    for l in d["lines"]:
        a, b = at.get(l["id"], (0, 0))
        q = unsure(l) if not l.get("cut") else []
        note = [WHY.get(l.get("why"), "הוצא") if l.get("cut") else "%.1f +%.1f" % (a, b - a)]
        note += ["לבדוק: " + ", ".join(q)] if q else []
        note += ["ספק: " + l["doubt"]] if l.get("doubt") and not l.get("cut") else []
        out.append("%s%s %s  // %s" % ("-" if l.get("cut") else "", l["id"], star(l["words"]), " | ".join(note)))
    out += ["", "[תמונות]", "// רגע = שורה אחת או רצף (L6 או L6-L7) ומה רואים, ומתחת: en (התיאור לציור), motion, item (מושג מרשימת הדיוק), או file (קובץ קיים). מחיקת הרגע מוציאה את התמונה."]
    hints = []
    for m in sorted(d["broll"], key=lambda m: m["a"]):
        ids = lines_of(p, m)
        if not ids:
            continue
        where = ids[0] if len(ids) == 1 else "%s-%s" % (ids[0], ids[-1])
        if not mine(m):
            hints.append("// רעיון מהמאגר ל-%s: %s%s" % (where, m["scene"], " (צילום אמיתי בלבד, לא AI)" if m.get("real") else ""))
            continue
        out.append("%s %s  // %s" % (where, m.get("scene") or "קובץ", tell_pic(p, m)))
        for k in ("en", "motion"):
            if m.get(k):
                out.append("  %s: %s" % (k, m[k]))
        if m.get("kid"):
            out.append("  item: %s" % m["kid"])
        if m.get("len"):
            out.append("  len: %s" % m["len"])
        if m.get("focus"):
            out.append("  focus: %.2f %.2f" % tuple(m["focus"]))
    for r, why in held:
        out.append("%s %s  // לא נכנס: %s" % (r["from"] if r["to"] == r["from"] else "%s-%s" % (r["from"], r["to"]), r["scene"], why))
        out += ["  %s: %s" % (k, r[k]) for k in ("en", "motion", "item", "file", "len", "focus") if r.get(k)]
    out += hints + ["// דיוק %s: %s. %s" % (k[0], people.dress(k[4]).rstrip("."), k[5]) for k in exact(p)]
    out += ["", "[מנגינה]", "// ריק = בלי מנגינה. כותבים שם מתוך tunes, או נתיב לקובץ, או drive:<מספר>. מתחת: level (עדינה / רגילה / מורגשת), ו-start (מאיפה היא מתחילה, 1:20)."]
    if d.get("music"):
        out += [d["music"]["name"], "  level: " + music.NAMES[d["music"]["level"]], "  start: " + clock(round(d["music"]["start"], 1))]
    out += ["", "[שער]", star(d["cover"]["words"])]
    for he, key in KEYS.items():
        out += ["", "[%s]" % he, d["texts"].get(key, "")]
    f = p.dir / FILE
    tmp = f.with_suffix(".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, f)
    return f


def exact(p):
    """מושגים מהתורה שנאמרו בסרטון, עם המראה המדויק שלהם."""
    out = []
    for l in moments.live(p.doc()):
        for k, _, _ in knowledge.find([w["t"] for w in l["words"]], p.state.get("parsha"))[:2]:
            if k[0] != "rebbe" and k not in out:
                out.append(k)
    return out


def sections(text):
    out, at = {}, None
    for n, raw in enumerate(HIDDEN.sub("", text).replace("\r", "").split("\n"), 1):
        m = re.match(r"^\s*\[([^\]]+)\]\s*$", raw)
        if m:
            at = m.group(1).strip()
            if at not in ("כתוביות", "תמונות", "מנגינה", "שער", *KEYS):
                raise ToolError("שורה %d: אין חלק בשם [%s]" % (n, at))
            out[at] = []
        elif at:
            out[at].append((n, raw))
    return out


def bare_line(raw):
    """בלי ההערה שבסוף השורה."""
    return re.split(r"(?:^|\s)//", raw, maxsplit=1)[0].strip()


HEAD = re.compile(r"^(-?)\s*(L\w+(?:\s*\+\s*L\w+)*)(?=\s|$)\s*(.*)$")


def read_captions(rows):
    """[{ids, parts: [(מחוץ לסרטון, [(מילה, הדגשה)])]}]"""
    out = []
    for n, raw in rows:
        s = bare_line(raw)
        if not s:
            continue
        m = HEAD.match(s)
        if m:
            ids = re.split(r"\s*\+\s*", m.group(2))
            out.append({"n": n, "ids": ids, "parts": [(bool(m.group(1)), unstar(m.group(3), ids[0]))]})
        elif not out:
            raise ToolError("שורה %d: חסר מספר כתובית" % n)
        else:
            cut = s.startswith("-")
            out[-1]["parts"].append((cut, unstar(s[1:].strip() if cut else s, "שורה %d" % n)))
    return out


def check_captions(d, groups):
    """בודק את כל הקובץ לפני שנוגעים במשהו: או שהכול נכנס, או ששום דבר לא משתנה."""
    order, by = [l["id"] for l in d["lines"]], {l["id"]: l for l in d["lines"]}
    seen, last = set(), -1
    for g in groups:
        for i in g["ids"]:
            if i not in by:
                raise ToolError("שורה %d בקובץ: אין כתובית %s" % (g["n"], i))
            if i in seen:
                raise ToolError("הכתובית %s מופיעה פעמיים בקובץ" % i)
            seen.add(i)
            if order.index(i) < last:
                raise ToolError("הכתובית %s לא במקומה: סדר המשפטים הוא סדר הצילום, ואי אפשר לשנות אותו" % i)
            last = order.index(i)
        if any(not words for _, words in g["parts"]):
            raise ToolError("הכתובית %s ריקה. כדי להוציא אותה מהסרטון שמים מקף לפני המספר ומשאירים את הטקסט" % g["ids"][0])
        a, b = order.index(g["ids"][0]), order.index(g["ids"][-1])
        between = [i for i in order[a:b + 1] if i not in g["ids"] and not by[i].get("cut")]
        if between:
            raise ToolError("אי אפשר לחבר את %s: ביניהן נמצאת %s" % ("+".join(g["ids"]), between[0]))
    return [i for i in order if i not in seen]


def put_captions(p, groups):
    """מחיל את השורות על המסמך, באותן פעולות בדיוק שיש במסך. מחזיר (מה נעשה, אזהרות)."""
    did, warn, passed = {}, [], []

    def count(k):
        did[k] = did.get(k, 0) + 1

    def line(i):
        return next(l for l in p.doc()["lines"] if l["id"] == i)
    for g in groups:
        first, parts = g["ids"][0], g["parts"]
        whole = len(parts) == 1 and len(g["ids"]) == 1
        for i in g["ids"]:
            if line(i).get("cut") and not (whole and parts[0][0]):
                p.apply({"op": "cut", "id": i, "on": False})
                count("הוחזרו")
        for i in g["ids"][1:]:
            p.apply({"op": "merge", "id": i})
            count("חוברו")
        want = [w for _, ws in parts for w, _ in ws]
        have = [w["t"] for w in line(first)["words"]]
        if want != have:
            p.apply({"op": "text", "id": first, "text": " ".join(want)})
            count("תוקנו")
            gone = [have[k] for a, b, x, y in edits.align(have, want) if x == y for k in range(a, b)]
            if gone and not parts[0][0]:
                warn.append("%s: \"%s\" ירד מהכתובית אבל עדיין נשמע בסרטון (כדי להוציא: לפצל ולשים מקף)" % (first, " ".join(gone)))
        cur, made = first, []
        for k in range(len(parts) - 1):
            r = p.apply({"op": "split", "id": cur, "before": plain(parts[k][1]), "after": " ".join(plain(ws) for _, ws in parts[k + 1:])})
            made.append(cur)
            cur = r["focus"]
            count("פוצלו")
        made.append(cur)
        for i, (cut, ws) in zip(made, parts):
            l = line(i)
            for k, w in enumerate(l["words"]):
                if w.get("sus") and not w.get("ok") and not w.get("u") and not cut:
                    passed.append(w["t"].strip(".,?!"))
                    p.apply({"op": "ok", "id": i, "k": k})
            for k, (w, h) in enumerate(ws):
                if bool(line(i)["words"][k].get("h")) != h or line(i)["words"][k].get("hs"):
                    p.apply({"op": "hl", "id": i, "k": k, "on": h})
                    count("הדגשות")
            if line(i).get("doubt") and not cut:
                p.apply({"op": "keep", "id": i})
            if bool(line(i).get("cut")) != cut:
                p.apply({"op": "cut", "id": i, "on": cut})
                count("הוצאו")
    if passed:
        did["מילים מסומנות אושרו כמו שהן"] = ", ".join(dict.fromkeys(passed))
    return did, warn


SPAN = re.compile(r"^(L\w+)(?:\s*[-–]\s*(L\w+))?(?=\s|$)\s*(.*)$")


def read_pics(rows):
    out = []
    for n, raw in rows:
        s = bare_line(raw)
        if not s:
            continue
        m = SPAN.match(s)
        kv = re.match(r"^(en|motion|item|file|len|focus)\s*:\s*(.*)$", s)
        if m:
            out.append({"n": n, "from": m.group(1), "to": m.group(2) or m.group(1), "scene": m.group(3).strip()})
        elif kv and out:
            v = kv.group(2).strip()
            if kv.group(1) in ("en", "motion") and re.search("[א-ת]", v):
                raise ToolError("שורה %d: %s נכתב באנגלית" % (n, kv.group(1)))
            out[-1][kv.group(1)] = v
        elif out and out[-1].get("en") and not re.search("[א-ת]", s):
            out[-1]["en"] += " " + s                       # תיאור שנשבר לכמה שורות
        else:
            raise ToolError("שורה %d בחלק התמונות לא ברורה: %s" % (n, s[:60]))
    return out


def clock(t):
    m, s = divmod(round(t, 2), 60)
    return ("%d:%05.2f" % (m, s)).rstrip("0").rstrip(".") if s % 1 else "%d:%02d" % (m, s)


def read_tune(rows):
    """{name, level, start}. name ריק = בלי מנגינה."""
    r, names = {"name": ""}, {v: k for k, v in music.NAMES.items()}
    for n, raw in rows:
        s = bare_line(raw)
        kv = re.match(r"^(level|start)\s*:\s*(.*)$", s)
        if not s:
            continue
        if not kv:
            if r["name"]:
                raise ToolError("שורה %d: מנגינה אחת לסרטון. כבר כתוב: %s" % (n, r["name"]))
            r["name"] = s
        elif kv.group(1) == "level":
            r["level"] = names.get(kv.group(2).strip(), kv.group(2).strip())
            if r["level"] not in music.LEVELS:
                raise ToolError("שורה %d: level הוא %s" % (n, " / ".join(names)))
        else:
            t = re.fullmatch(r"(?:(\d+):)?(\d+(?:\.\d+)?)", kv.group(2).strip())
            if not t:
                raise ToolError("שורה %d: start כותבים כך: 1:20" % n)
            r["start"] = int(t.group(1) or 0) * 60 + float(t.group(2))
    return r


def tune_file(name):
    """שם מהתיקייה, נתיב לקובץ, או ניגון מהדרייב. מחזיר את השם שלו בתיקיית המנגינות."""
    at = (name[6:].strip(), True) if name.lower().startswith("drive:") else drive.linked(name)
    if at:
        if not at[1]:
            raise ToolError("זה קישור לתיקייה. לראות מה יש בה: tunes \"%s\"" % name)
        return drive.keep(at[0], drive.one(at[0])["rows"][0]["file"])
    f = Path(name).expanduser()
    if f.is_absolute() and f.is_file():
        home = common.MUSIC_DIR.resolve()
        return f.resolve().relative_to(home).as_posix() if home in f.resolve().parents else music.keep(f, f.name)
    rows, want = music.tunes(60), drive.plain(name)
    hit = [r["f"] for r in rows if r["f"] == name] or [r["f"] for r in rows if drive.plain(r["name"]) == want] or [r["f"] for r in rows if want and all(w in drive.plain(r["f"]) for w in want.split())]
    if len(hit) != 1:
        raise ToolError("כמה מנגינות מתאימות ל\"%s\": %s" % (name, ", ".join(hit[:4])) if hit else "אין בתיקייה מנגינה בשם \"%s\". לחיפוש: tunes %s" % (name, name))
    return hit[0]


def put_tune(p, r):
    """המנגינה שבקובץ היא המנגינה של הסרטון. מחזיר מה השתנה."""
    cur = p.doc().get("music")
    if not r["name"]:
        if cur:
            p.apply({"op": "music", "name": ""})
        return "הוסרה" if cur else ""
    name = cur["name"] if cur and r["name"] == cur["name"] else tune_file(r["name"])
    op = {k: v for k, v in (("name", name if not cur or name != cur["name"] else None), ("level", r.get("level")), ("start", r.get("start"))) if v is not None}
    if "name" not in op:
        op = {k: v for k, v in op.items() if (v != cur[k] if k == "level" else abs(v - cur[k]) > 0.06)}
    if op:
        p.apply({"op": "music", **op})
    return "" if not op else "נבחרה" if "name" in op else "עודכנה"


def put_pics(p, rows):
    """הרשימה שבקובץ היא כל התמונות של הסרטון: מה שנמחק יורד, מה שלא השתנה נשאר, והשאר נוסף. מחזיר (מספר שינויים, אזהרות, מה שלא נכנס ולמה)."""
    d, warn, did, new, held = p.doc(), [], 0, [], []
    L = moments.live(d)
    idx = {l["id"]: k for k, l in enumerate(L)}
    old = {tuple(ids[:1] + ids[-1:]): m for m in d["broll"] for ids in [lines_of(p, m)] if ids and mine(m)}
    keep = set()
    for r in rows:
        if r["from"] not in idx or r["to"] not in idx:
            held.append((r, "השורה לא נמצאת בסרטון"))
            continue
        if r.get("item") and r["item"] not in knowledge.BY_ID and r["item"] not in scenes.BY_ID:
            warn.append("%s: אין במאגר מושג בשם %s" % (r["from"], r.pop("item")))
        m = old.get((r["from"], r["to"]))
        if m is not None and not r.get("file"):
            keep.add(m["id"])
            if (r.get("en") or "") != (m.get("en") or "") or (r["scene"] and r["scene"] != (m.get("scene") or "קובץ") and m.get("scene")):
                with p.lock:
                    fresh = (r.get("en") or "") != (m.get("en") or "")
                    m.update(scene=r["scene"], en=r.get("en") or "", motion=r.get("motion") or "", prompt=moments.prompt_from(r.get("en") or r["scene"], r.get("item")), kid=r.get("item"))
                    p.save()
                if fresh:
                    pictures.Maker.again(engine_().maker, p, m["id"], new=True)
                did += 1
            elif (r.get("motion") or "") != (m.get("motion") or ""):
                m["motion"] = r.get("motion") or ""
                p.save()
            tune(p, m, r)
        else:
            new.append(r)
    gone = [m for m in d["broll"] if m["id"] not in keep]
    if gone:
        did += sum(mine(m) for m in gone)
        with p.lock:
            d["broll"] = [m for m in d["broll"] if m["id"] in keep]
            p.save()
    drawn = [r for r in new if not r.get("file")]
    for r in list(drawn):
        if not r.get("en"):
            held.append((r, "חסר תיאור באנגלית (en) או קובץ (file)"))
            drawn.remove(r)
        elif pictures.BAN.search(pictures.drop_negatives(r["en"])) and r.get("item") not in pictures.PRECISE:
            held.append((r, "יש בתיאור משהו שלא מציירים כאן (%s)" % pictures.BAN.search(pictures.drop_negatives(r["en"])).group()))
            drawn.remove(r)
    got = moments.from_plan(p.doc(), p.segs(), [{"from": idx[r["from"]], "to": idx[r["to"]], "scene": r["scene"] or r["en"][:80], "en": r["en"], "motion": r.get("motion"), "kid": r.get("item"), "score": 5} for r in drawn])
    if got:
        p.set_plan(got)
        did += len(got)
    for r in drawn:
        if not any(abs(g["a"] - L[idx[r["from"]]]["a"]) < 0.01 for g in got):
            held.append((r, why_not(p, idx[r["from"]], idx[r["to"]])))
    for r in new:
        if r.get("file"):
            place(p, r)
            did += 1
    for m in p.doc()["broll"]:
        r = next((r for r in new if lines_of(p, m)[:1] == [r["from"]]), None)
        if r:
            tune(p, m, r)
    return did, warn + ["%s לא נכנס: %s" % (r["from"], why) for r, why in held], held


def tune(p, m, r):
    """אורך ומיקוד, אם נכתבו."""
    if r.get("len") and float(r["len"]) != m.get("len"):
        p.apply({"op": "b_len", "id": m["id"], "value": r["len"]})
    if r.get("focus"):
        x, y = [float(v) for v in re.split(r"[\s,]+", r["focus"])[:2]]
        if [round(x, 2), round(y, 2)] != [round(v, 2) for v in m.get("focus") or []]:
            p.apply({"op": "b_focus", "id": m["id"], "x": x, "y": y})


def place(p, r):
    """קובץ קיים (תמונה או סרטון של המשתמש, או שהוכן בכלי אחר) נכנס בדיוק על השורות האלה."""
    f = Path(r["file"].strip("\"'"))
    f = f if f.is_absolute() else Path.cwd() / f
    if not f.exists():
        raise ToolError("הקובץ לא נמצא: %s" % f)
    rec = p.add_file(f, f.name)
    mid = p.apply({"op": "b_add", "line": r["from"], "to": r["to"], "scene": r["scene"] or f.stem, "file": rec["id"]})["moment"]
    p.apply({"op": "b_file", "id": mid, "file": rec["id"]})


def why_not(p, i, j):
    """למה הכללים לא נותנים לשים תמונה על השורות האלה."""
    d, segs = p.doc(), p.segs()
    L, free = moments.live(d), moments.free_lines(d, segs)
    if i not in free:
        if cuts.to_out(segs, L[i]["a"]) < moments.FIRST:
            return "בשנייה וחצי הראשונות רואים את הפנים"
        if i >= moments.closing(L) or moments.is_cta([w["t"] for w in L[i]["words"]]):
            return "בפנייה לצופים רואים את הפנים"
        return "קצר מדי או בתוך הלוגואים של הסיום"
    if free.get(j, free[i])[1] - free[i][0] < 1.0:
        return "פחות משנייה: לצרף גם את השורה הבאה"
    return "צמוד מדי לתמונה אחרת (צריך שנייה של פנים ביניהן), או שכבר יש תמונות בחצי מהסרטון"


# ---------- בדיקת איכות של החלוקה ----------
def lint(p):
    d, out = p.doc(), []
    L, segs = moments.live(d), p.segs()
    at = {i: b - a for i, a, b in cuts.caption_times(d["lines"], segs)}
    for k, l in enumerate(L):
        ws = [w["t"] for w in l["words"]]
        t, sec = " ".join(ws), at.get(l["id"], 1)
        if len(t) > captions.MAX_CHARS or len(ws) > captions.MAX_WORDS:
            out.append("%s ארוכה (%d תווים)" % (l["id"], len(t)))
        if len(t) / max(sec, 0.3) > 24:
            out.append("%s מהירה מדי לקריאה (%.1f שנ')" % (l["id"], sec))
        if any(re.search(r"[.?!]$", w) and not w.endswith("..") for w in ws[:-1]):
            out.append("%s: שני משפטים בכתובית אחת" % l["id"])
        groups = sum(bool(w.get("h")) and not (q and l["words"][q - 1].get("h")) for q, w in enumerate(l["words"]))
        if groups > 1:
            out.append("%s: יותר מהדגשה אחת" % l["id"])
        if k + 1 < len(L):
            nx = [w["t"] for w in L[k + 1]["words"]]
            if captions.glue_costs(ws + nx, None)[len(ws) - 1] >= captions.UNBREAKABLE and not re.search(r"[.,?!:]$", ws[-1]):
                out.append("אחרי %s נשבר צירוף: %s | %s" % (l["id"], " ".join(ws[-2:]), nx[0]))
    T = d["texts"]
    if len(T.get("youtube", "")) > 60:
        out.append("הכותרת ליוטיוב ארוכה מ-60 תווים")
    top = 5 if brand.get("tags") == brand.TAGS else 7          # האשטגים קבועים שהמשתמש קבע נכנסים כולם
    if not 3 <= T.get("instagram", "").count("#") <= top:
        out.append("באינסטגרם צריך 3 עד %d האשטגים" % top)
    if d.get("music") and music.quiet_days():
        out.append("היום בימי %s: לוודא עם המשתמש שהוא רוצה מנגינה" % music.quiet_days())
    if len(d["cover"]["words"]) > 9:
        out.append("השער ארוך: עדיף עד 5 מילים")
    return out


# ---------- גיליון להסתכלות ----------
def montage(items, out, cols=5, w=250):
    """[(תמונה, כיתוב באנגלית)] -> גיליון אחד קטן, כדי לראות הכול במבט אחד."""
    h = int(w * 16 / 9)
    rows = (len(items) + cols - 1) // cols
    page = np.full((rows * (h + 30) + 6, min(cols, len(items)) * (w + 8) + 6, 3), 245, np.uint8)
    for k, (im, label) in enumerate(items):
        y, x = (k // cols) * (h + 30) + 28, (k % cols) * (w + 8) + 6
        z = min(w / im.shape[1], h / im.shape[0])
        im = cv2.resize(im, (max(1, int(im.shape[1] * z)), max(1, int(im.shape[0] * z))), interpolation=cv2.INTER_AREA)
        page[y:y + im.shape[0], x:x + im.shape[1]] = im
        cv2.putText(page, label, (x + 2, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (30, 30, 30), 1, cv2.LINE_AA)
    cv2.imencode(".jpg", page, [1, 86])[1].tofile(str(out))
    return out


def shots(path, times, width):
    """פריימים מהסרטון המוכן, לפי סדר הזמנים שביקשו."""
    got = media.sample_frames(path, sorted(times), width)
    return {round(t, 3): im for t, im in got}


# ---------- פקודות ----------
_engine = []


def engine_():
    if not _engine:
        s = dict(read_json(SHARED / "settings.json", {}) or {}, mode="review")
        write_json(DATA / "settings.json", s)
        e = engine.Engine()
        e.make_preview = lambda p, cb=None: None          # תצוגה לחלון: כאן אין בה צורך
        _engine.append(e)
    return _engine[0]


def follow(p, end):
    """מדווח בקצרה על השלבים, בזמן שעבודה ארוכה רצה."""
    last, t0, told = None, time.time(), time.time()
    while not end.wait(1):
        s = p.state.get("stage")
        if s and s != last:
            say("  %s..." % s)
            last, told = s, time.time()
        elif time.time() - told > 75:
            say("  %d%% (עברו %s)" % (100 * (p.state.get("progress") or 0), about((time.time() - t0) / 60)))
            told = time.time()


def working(p, fn):
    end = threading.Event()
    threading.Thread(target=follow, args=(p, end), daemon=True).start()
    engine.keep_awake(True)
    try:
        return fn()
    finally:
        engine.keep_awake(False)
        end.set()


def twin(sig):
    """המערכת כבר עיבדה את הצילום הזה? לוקחים משם עותק, עם כל התיקונים שהמשתמש עשה, ולא מתמללים שוב."""
    if SHARED == DATA:
        return None
    size = sorted(x.rsplit(":", 1)[1] for x in sig.split("|"))
    for d in sorted((SHARED / "projects").glob("*"), reverse=True):
        s = read_json(d / "project.json", {}) or {}
        if s.get("sig") and sorted(x.rsplit(":", 1)[1] for x in s["sig"].split("|")) == size and (d / "doc.json").exists() and not s.get("asleep"):
            return d, s
    return None


def take(p, d, s):
    for sub in ("work", "media", "history"):
        for f in (d / sub).glob("*") if (d / sub).exists() else []:
            if f.is_file() and not f.name.startswith("edit-") and ".part" not in f.name:
                t = p.dir / sub / f.name
                t.parent.mkdir(parents=True, exist_ok=True)
                try:
                    if sub != "work" or f.suffix not in (".mp4", ".wav"):
                        raise OSError
                    os.link(f, t)                      # קבצי העבודה הגדולים לא משתנים אף פעם, ולכן אין צורך בעותק שני על הדיסק
                except OSError:
                    shutil.copyfile(f, t)
    for n in ("analysis.json", "pictures.json", "doc.json"):
        if (d / n).exists():
            shutil.copyfile(d / n, p.dir / n)
    p._doc = p._ana = p._pics = None
    p.set(ideas=True, extras_done=True, rules=s.get("rules", 0), parsha=p.state.get("parsha") or s.get("parsha"), name=p.state.get("name"))


def brief(p):
    d, segs = p.doc(), p.segs()
    L = moments.live(d)
    out = [l for l in d["lines"] if l.get("cut")]
    q = [x for l in L for x in unsure(l)]
    say("%s | %d כתוביות, %.1f שניות מתוך %.1f של צילום | %s" % (p.name, len(L), cuts.total(segs), p.analysis()["frames"] / 30, "פרשה: " + p.state["parsha"] if p.state.get("parsha") else "בלי פרשה"))
    if out:
        say("הוצאו: " + ", ".join("%s (%s)" % (l["id"], WHY.get(l.get("why"), "?")) for l in out))
    if q:
        say("מילים לבדיקה: " + ", ".join(q))
    m = d.get("music")
    if m:
        say("מנגינה: %s (%s)%s" % (music.title(m["name"]), music.NAMES[m["level"]], ", הקבועה של המשתמש" if m.get("auto") else ""))


def cmd_open(a):
    src = [Path(f).expanduser().resolve() for f in a.video]
    for f in src:
        if not f.exists():
            raise ToolError("הקובץ לא נמצא: %s" % f)
        if f.suffix.lower() not in common.VIDEO_EXT:
            raise ToolError("זה לא קובץ סרטון: %s" % f.name)
        try:
            media.probe(f)
        except ToolError as e:
            raise ToolError("לא הצלחתי לפתוח את %s. כנראה הקובץ לא הועתק עד הסוף, או שהוא פגום" % f.name) from e
    E, sig = engine_(), engine.Engine.sig_of(src)
    try:
        E.tidy(days=21)
    except Exception as e:  # noqa: BLE001
        _log("tidy:", e)
    p = None if a.again else next((q for q in project.all_projects() if q.state.get("sig") == sig and not q.state.get("hidden")), None)
    if p is None:
        p = project.create(a.name or src[0].stem, src, sig, [])
        t = None if a.again else twin(sig)
        if t:
            take(p, *t)
            say("המערכת כבר עיבדה את הצילום הזה: ממשיך מהעותק שלה, כולל התיקונים שנעשו בה.")
    write_json(WHERE, {"pid": p.id})
    with Busy(p):
        change = {k: v for k, v in (("name", common.safe_name(a.name) if a.name else None), ("parsha", a.parsha)) if v}
        if change:
            p.set(**change)
            if p.has_doc() and "parsha" in change:             # ההאשטג והכותרת לפי הפרשה, חוץ ממה שכבר נכתב כאן
                p.retext()
        if p.has_doc() and p.state.get("status") != "done" and not p.state.get("approved"):
            if E.older(p):                                   # הכללים השתפרו מאז, ואיש עוד לא שינה בו כלום
                p.set(status="queued", again=True)
            else:
                p.refresh()
        if not p.has_doc() or p.state.get("status") not in ("review", "done"):
            t0 = time.time()
            try:
                working(p, lambda: E._process(p))
            except Exception as e:
                p.set(status="error", error=str(e)[:300])
                raise
            if time.time() - t0 > 20:
                say("מוכן אחרי %.1f דקות" % ((time.time() - t0) / 60))
        brief(p)
        say("קובץ העריכה: %s" % write_file(p))


def snap(p):
    """עותק של המסמך לפני שינוי, כדי ש-undo יחזיר אותו."""
    h = p.dir / "before"
    h.mkdir(exist_ok=True)
    old = sorted(h.glob("*.json"), key=lambda f: int(f.stem))
    n = int(old[-1].stem) + 1 if old else 1
    write_json(h / ("%d.json" % n), {"doc": p.doc(), "pics": p.pics()})
    for f in old[:-30]:
        f.unlink(missing_ok=True)
    return h / ("%d.json" % n)


def cmd_save(a):
    p = ready(current(a.id))
    f = Path(a.file) if a.file else p.dir / FILE
    if not f.exists():
        raise ToolError("אין קובץ עריכה. להריץ show")
    try:
        S = sections(f.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as e:
        raise ToolError("קובץ העריכה לא נשמר ב-UTF-8. להריץ show ולערוך שוב") from e
    if not S:
        raise ToolError("אין בקובץ חלקים כמו [כתוביות]. להריץ show ולערוך שוב")
    with Busy(p):
        d = p.doc()
        groups = read_captions(S.get("כתוביות", []))
        rows, tune = read_pics(S.get("תמונות", [])), read_tune(S["מנגינה"]) if "מנגינה" in S else None
        lost = check_captions(d, groups) if groups else []
        was = {"cover": star(d["cover"]["words"]), **{k: d["texts"].get(k, "") for k in KEYS.values()}}
        before, back = {l["id"] for l in d["lines"]}, snap(p)
        rev = d["rev"]
        try:
            did, warn = put_captions(p, groups)
            n, more, held = put_pics(p, rows) if "תמונות" in S else (0, [], [])
            if n:
                did["רגעים של תמונות"] = n
            t = put_tune(p, tune) if tune else ""
            if t:
                did["מנגינה"] = t
            cov = " ".join(bare_line(r) for _, r in S.get("שער", [])).strip()
            pairs = unstar(cov, "השער") if cov else []
            if cov and pairs != unstar(was["cover"]):
                p.apply({"op": "cover", "text": plain(pairs)})
                for k, (w, h) in enumerate(pairs[:14]):
                    if bool(p.doc()["cover"]["words"][k].get("h")) != h:
                        p.apply({"op": "cover", "hl": k})
                did["שער"] = "עודכן"
            for he, key in KEYS.items():
                v = "\n".join(r.rstrip() for _, r in S.get(he, [])).strip()
                if he in S and v and v != was[key].strip():
                    p.apply({"op": "texts", "key": key, "value": v})
                    did[he] = "עודכן"
        except Exception:
            b = read_json(back)                          # או הכול או כלום
            p._doc, p._pics = b["doc"], b["pics"]
            p._doc["rev"] = p.doc()["rev"] + 100
            p.save()
            raise
        if p.doc()["rev"] == rev:
            back.unlink(missing_ok=True)
        warn += more + lint(p)
        fresh = [l for l in p.doc()["lines"] if l["id"] not in before]
        out = write_file(p, held)
        L = moments.live(p.doc())
        say("נשמר%s. %d כתוביות, %.1f שניות." % (": " + ", ".join("%s %s" % (k, v) for k, v in did.items()) if did else ", בלי שינויים", len(L), cuts.total(p.segs())))
        for l in fresh:
            say("  שורה חדשה %s%s: %s" % (l["id"], " (מחוץ לסרטון)" if l.get("cut") else "", edits.text_of(l)))
        if lost and groups:
            say("  מה שלא היה בקובץ לא השתנה: %s. (להוציא שורה מהסרטון: מקף לפני המספר)" % (", ".join(lost) if len(lost) < 5 else "%d שורות" % len(lost)))
        for w in warn:
            say("  ! " + w)
        if out and did:
            say("הקובץ נכתב מחדש. לקרוא אותו שוב לפני עריכה נוספת.")


def cmd_show(a):
    p = ready(current(a.id))
    brief(p)
    with Busy(p):
        say("קובץ העריכה: %s" % write_file(p))


def cmd_undo(a):
    p = ready(current(a.id))
    old = sorted((p.dir / "before").glob("*.json"), key=lambda f: int(f.stem)) if (p.dir / "before").exists() else []
    if not old:
        raise ToolError("אין מה לבטל")
    with Busy(p):
        rev, b = p.doc()["rev"], read_json(old[-1])
        p._doc, p._pics = b["doc"], b["pics"]
        p._doc["rev"] = rev
        p.save()
        p.save_pics()
        old[-1].unlink(missing_ok=True)
        old[-1].with_suffix(".json.bak").unlink(missing_ok=True)
        write_file(p)
        say("השמירה האחרונה בוטלה. %d כתוביות, %.1f שניות. הקובץ נכתב מחדש." % (len(moments.live(p.doc())), cuts.total(p.segs())))


# ---------- תמונות ----------
def pic_rows(p):
    return [(lines_of(p, m)[0], m) for m, _, _ in moments.placed(p.doc(), p.segs(), need_file=False) if mine(m) and lines_of(p, m)]


def pick_rows(p, ids):
    R = dict(pic_rows(p))
    bad = [i for i in ids if i not in R]
    if bad:
        raise ToolError("אין רגע שמתחיל ב-%s. הרגעים: %s" % (bad[0], ", ".join(R) or "אין"))
    return [(i, R[i]) for i in ids]


def pic_sheet(p, rows):
    """כל התמונות המוכנות בגיליון אחד; מקטע מוצגות ארבע תמונות לפי הסדר."""
    items = []
    for i, m in rows:
        f = p.files().get(m.get("file") or "")
        if not f:
            continue
        if f["kind"] == "video":
            items += [(im, "%s clip %d/4" % (i, k + 1)) for k, im in enumerate(pictures.frames_of(p.media / f["file"]))]
        else:
            items.append((pictures.compose.read_image(p.media / f["file"]), i))
    return montage(items, p.dir / "pics.jpg", cols=4, w=330) if items else None


def pic_report(p):
    rows = pic_rows(p)
    for i, m in rows:
        say("  %s %s: %s" % (i, (m.get("scene") or "")[:60], tell_pic(p, m)))
    look = [(i, m) for i, m in rows if (p.files().get(m.get("file") or "") or {}).get("ai") and p.files()[m["file"]].get("ok") != "user"]
    if look:
        say("להסתכל בעין: %s" % pic_sheet(p, look))
        say("ואז: pics ok %s | pics again L.. (אחרי שינוי התיאור או כמו שהוא) | pics still L.. (קטע לא טוב: לחזור לתמונה)" % " ".join(i for i, _ in look))


def reach():
    """האם מכאן אפשר בכלל להגיע לציירים המתנדבים. בצ'אט הרשת בדרך כלל סגורה, ואז לא מחכים לחינם."""
    try:
        return net.fetch("https://aihorde.net/api/v2/status/heartbeat", timeout=12, tries=1)[0] == 200
    except (net.Offline, ValueError):
        return False


def by_hand(p):
    """אין מכאן גישה לציור: רשימה שאפשר להעתיק לכל כלי תמונות, והקבצים שהמשתמש יצרף נכנסים עם file."""
    say("אין מכאן גישה לשירותי הציור. הסרטון שלם גם בלי תמונות. אפשר לתת למשתמש את הרשימה, והוא יצרף תמונות או קטעים משלו:")
    for i, m in pic_rows(p):
        if not m.get("file"):
            say("  %s | %s | %s" % (i, m.get("scene") or "", " ".join(edits.text_of(l) for l in moments.live(p.doc()) if l["id"] in lines_of(p, m))))
            if m.get("en"):
                say("     %s. Vertical 9:16 photo, realistic, no text" % people.dress(m["en"]).rstrip("."))
    say("הגיע קובץ? כותבים מתחת לרגע שלו: file: <הנתיב>, ואז save.")


# ---------- נוסח מול הקול ----------
def whole(now, t):
    """נוסח של מילה או שתיים נכנס לתוך הכתובית, במקום המילים שהכי דומות לו: לקול משווים את כל מה שנאמר בה."""
    import hear
    A, B = hear.spoken(now).split(), hear.spoken(t).split()
    if not B or len("".join(B)) > 0.6 * len("".join(A)):
        return t
    r, i, j = max((difflib.SequenceMatcher(None, "".join(A[i:j]), "".join(B), False).ratio(), i, j) for i in range(len(A)) for j in range(i + 1, min(len(A), i + len(B) + 1) + 1))
    return " ".join(A[:i] + B + A[j:]) if r >= 0.3 else t


def cmd_hear(a):
    """איזה נוסח מתאים יותר למה שנאמר בכתובית. עובד בתמלול הקל, ששומר את מה ששמע."""
    import hear
    p = ready(current(a.id))
    f = p.work / "ear.npz"
    if not f.exists():
        raise ToolError("הסרטון הזה תומלל במודל הגדול, שכבר השווה בין האפשרויות. ספק שנשאר: לשאול את המשתמש")
    L = moments.live(p.doc()) + [l for l in p.doc()["lines"] if l.get("cut")]
    l = next((x for x in L if x["id"] == a.line), None)
    if not l:
        raise ToolError("אין כתובית %s" % a.line)
    now = edits.text_of(l)
    texts_ = list(dict.fromkeys([now] + [whole(now, t) for t in a.text]))
    rows = sorted(zip(hear.compare(f, l["a"], l["b"], texts_), texts_), reverse=True)
    top = rows[0][0]
    say("%s, מול הקול:" % l["id"])
    for s, t in rows:
        say("  %s %s%s" % ("✓" if s == top else "≈" if s > top - 8 else "✗", t, "  (הנוסח שבקובץ)" if t == now else ""))
    if top < -900:
        say("אף נוסח לא מתאים לקול. אולי חסרות מילים, או שהכתובית מכסה רק חלק ממה שנאמר.")
    elif len(rows) > 1:
        say("✗ = לא נאמר שם. ≈ = אפשרי. ראשון עומד בדרך כלל מה שהתמלול שמע, וזה לא אומר שהוא נכון: אם הוא לא הגיוני, בוחרים נוסח הגיוני שמסומן ≈.")


# ---------- לוגו ופרטים ----------
def brand_sheet():
    """איך זה נראה: כתובית, פינה, סיום ושער, על רקע פשוט."""
    import stage
    page = np.zeros((1920, 1080, 3), np.uint8)
    page[:] = np.linspace(150, 205, 1920)[:, None, None].astype(np.uint8)
    end, side = page.copy(), "left" if brand.get("side") == "left" else "right"
    words = [{"t": "כך", "h": 0, "g": 0}, {"t": "נראית", "h": 0, "g": 0}, {"t": "הדגשה", "h": 1, "g": 0}]
    with stage.Stage() as st:
        cap = engine.compose.Layer(*st.caption(words, 1315), 0, 9)
        if brand.get("corner"):
            engine.compose.Layer(*st.corner(side), 0, 9).draw(page, 1)
        cap.draw(page, 1)
        anim = stage.anim_info()
        card, disc, box = st.closing(side, still=not anim)
        engine.compose.Layer(*card, 0, 9).draw(end, 1)
        if anim:
            engine.compose.Anim(anim, disc, box, 0, 3).draw(end, 2.4)
        else:
            engine.compose.Layer(*disc, 0, 9).draw(end, 1)
        cap.draw(end, 1)
        cov = cv2.imdecode(np.frombuffer(st.cover(engine.cover.jpeg(np.full_like(page, 170), 90), words, side, "50% 0"), np.uint8), 1)
    return montage([(page, "video"), (end, "ending"), (cov, "cover")], DATA / "brand.jpg", cols=3, w=330)


def cmd_brand(a):
    what, v = (a.what + [None])[0], a.what[1:]
    one = " ".join(v)
    same = {"main": "nogea", "second": "chabad", "anim": "anim", "color": "hi", "box": "box", "corner": "corner", "side": "side", "hats": "hats", "tags": "tags", "ending": "ending"}
    note = ""
    if what in ("main", "second", "anim") and v:
        if what == "anim" and one == "off":
            brand.drop("anim")
        else:
            f = Path(one).expanduser()
            if not f.is_file():
                raise ToolError("הקובץ לא נמצא: %s" % one)
            note = brand.put(same[what], f)
    elif what in ("corner", "hats") and one in ("on", "off"):
        brand.details({what: one == "on"})
    elif what in ("color", "box", "side", "tags", "ending") and v:
        brand.details({same[what]: one})
    elif what == "reset":
        bad = [x for x in v if x not in same and x != "all"]
        if bad:
            raise ToolError("אין פרט בשם %s. יש: %s" % (bad[0], " ".join(same)))
        brand.reset(*[same[x] for x in v if x != "all"])
    elif what == "pack":
        out = brand.pack()
        say("סקיל מעודכן לצ'אט, עם הלוגו, הפרטים והמילים שנלמדו: %s (%.0fMB)" % (out, out.stat().st_size / 1e6))
        return say("המשתמש מעלה אותו במקום הקודם: Customize > Skills > Add > Upload skill. מכאן אי אפשר לעשות את זה בשבילו.")
    elif what:
        raise ToolError("brand | brand main|second \"<תמונה>\" | brand anim \"<סרטון קצר>\"|off | brand color|box \"#ffcb47\" | brand corner on|off | brand side auto|right|left | brand hats on|off | brand tags \"#א #ב\" | brand ending \"<שורה>\" | brand reset [מה] | brand pack")
    for x in brand.tell():
        say("  " + x)
    if note:
        say("  ! " + note)
    if what in ("tags", "ending", "reset"):
        for p in project.all_projects():
            if p.has_doc() and p.state.get("status") == "review" and not p.state.get("hidden") and p.retext():
                with Busy(p):
                    write_file(p)
    if what not in ("tags", "ending", "hats"):
        say("להסתכל בעין: %s" % brand_sheet())
    if what:
        say(("זה נכנס לכל תמונה שתצויר מעכשיו. תמונה שכבר קיימת: pics again L.." if what == "hats" else "זה נכנס לכל הסרטונים הבאים. סרטון שכבר מוכן: render שוב.")
            + (" כדי שגם הסקיל שבצ'אט ישתנה: brand pack" if HOME else " בשיחה חדשה זה מתחיל מחדש. כדי שיישאר: brand pack"))


def cmd_pics(a):
    p, M = ready(current(a.id)), engine_().maker
    if a.what:
        verb, ids = a.what[0], a.what[1:]
        if verb not in ("look", "ok", "again", "still"):
            raise ToolError("pics, pics look, pics ok L.., pics again L.., pics still L..")
        with Busy(p):
            if verb == "look":                             # רק גיליון למבט: לא מציירים ולא מזמינים כלום
                pic_report(p)
                return
            if not ids:
                raise ToolError("לכתוב אילו רגעים: pics %s %s" % (verb, " ".join(i for i, m in pic_rows(p) if m.get("file")) or "L4"))
            rows = pic_rows(p) if ids == ["all"] else pick_rows(p, ids)
            for i, m in rows:
                if verb == "ok" and m.get("file"):
                    p.mark_file(m["file"], ok="user")
                elif verb == "again":
                    M.again(p, m["id"], new=True)
                elif verb == "still":
                    M.calm(p, m["id"])
            write_file(p)
            say({"ok": "אושרו", "again": "יוזמנו מחדש בהרצה הבאה של pics", "still": "חזרו לתמונה"}[verb] + ": " + ", ".join(i for i, _ in rows))
        return
    with Busy(p) as lock:
        if not pic_rows(p):
            raise ToolError("אין רגעים. כותבים אותם בחלק [תמונות] ב-%s, ואז save" % FILE)
        with p.lock:                                       # הצעות כלליות שלא נבחרו כאן לא מוזמנות
            d = p.doc()
            if any(not mine(m) for m in d["broll"]):
                d["broll"] = [m for m in d["broll"] if mine(m)]
                p.save()
        if common.LIGHT and not M.cloud() and any(j["st"] in ("wait", "asked") for _, j in M.wanted(p, every=True)) and not reach():
            by_hand(p)
            return
        t0, off, asked = time.time(), False, False
        todo = lambda: [(m, j) for m, j in M.wanted(p, every=True) if mine(m) and j["st"] in ("wait", "asked")]  # noqa: E731
        say("מכין תמונות (%s)" % ("בחשבון המחובר, כדקה לתמונה" if M.cloud() else "אצל מתנדבים, בדרך כלל כחצי שעה לכולן יחד") if todo() else "אין תמונה שמחכה לציור.")
        while True:
            left = todo()
            if not left:
                break
            if lock.asked():
                say("ההמתנה נעצרה בשביל פקודה אחרת. ההזמנות נשמרו: להריץ שוב pics.")
                return
            if time.time() - t0 > a.minutes * 60:
                say("עברו %d דקות. לא מעכבים את הסרטון: render, ומיד אחריו pics --minutes 3 פעם אחת. מה שהגיע ייאסף, ומה שנמחק מהתור יוזמן מחדש." % a.minutes)
                break
            try:
                did, off = M.step(p, only="still"), False
            except net.Offline:
                if not off:
                    say("אין כרגע אינטרנט. מחכה.")
                did, off = False, True
                time.sleep(15)
            if not asked and all(j["st"] == "asked" for _, j in left):
                asked = True
                say("  הוזמנו %d. מחכה בתור..." % len(left))
            if not did:
                time.sleep(4)
        write_file(p)
        pic_report(p)


def cmd_clips(a):
    p, M = ready(current(a.id)), engine_().maker
    with Busy(p) as lock:
        rows = pick_rows(p, a.lines) if a.lines else pic_rows(p)
        rows = [(i, m) for i, m in rows if (p.files().get(m.get("file") or "") or {}).get("kind") == "image" and p.files()[m["file"]].get("ai")]
        if any(p.files()[m["file"]].get("ok") != "user" for _, m in rows):
            raise ToolError("קודם מאשרים את התמונות: pics look, להסתכל, ואז pics ok עם המספרים")
        if not rows:
            raise ToolError("אין תמונות שאפשר להניע")
        rest = services.resting("spaces")
        if rest:
            say("המכסה היומית של הקטעים נגמרה, ותתחדש ב-%s. התמונות נשארות, והן נעות בעדינות גם כך." % time.strftime("%H:%M (%d.%m)", time.localtime(rest)))
            return
        J, t0 = p.pics()["jobs"], time.time()
        for _, m in rows:
            j = J.setdefault(m["id"], {"n": 0, "seed": pictures.seed()})
            j.update(st="clip", still=m["file"], move=1, next=0, en=j.get("en") or m.get("en") or pictures.describe(m), motion=m.get("motion") or "")
        p.save_pics()
        say("מניע %d תמונות (כשתי דקות לכל אחת, עד שהמכסה החינמית נגמרת)" % len(rows))
        mids = {m["id"] for _, m in rows}
        while time.time() - t0 < a.minutes * 60 and not lock.asked():
            left = [j for m, j in M.wanted(p, every=True) if m["id"] in mids and j["st"] == "clip" and j.get("next", 0) < time.time() + 90]
            if not left or services.resting("spaces"):
                break
            try:
                did = M.step(p, only="clip")
            except net.Offline:
                did = False
                time.sleep(15)
            if not did:
                time.sleep(3)
        for m in mids:
            if J.get(m, {}).get("st") == "clip":
                J[m]["st"] = "done"
        p.save_pics()
        write_file(p)
        pic_report(p)


def cmd_tunes(a):
    """מה יש בתיקיית המנגינות, וחיפוש בניגונים שבדרייב."""
    q = " ".join(a.words)
    at, want, s = drive.linked(q), drive.plain(q).split(), settings().get("music")
    if not at:
        rows = [r for r in music.tunes(60) if all(w in drive.plain(r["f"]) for w in want)]
        say("בתיקייה %s:%s" % (common.MUSIC_DIR, "" if rows else " אין" + (" מתאימות" if q else "")))
        for r in rows:
            say("  %s%s%s" % (r["f"], "  " + clock(round(r["dur"])) if r.get("dur") else "", "  (הקבועה של המשתמש)" if s and s["name"] == r["f"] else ""))
    R = (drive.one if at[1] else drive.listing)(at[0]) if at else drive.search(q)
    if R.get("albums"):
        say("בדרייב, שקטים ובלי שירה: %s. לחיפוש: tunes <מילים מהשם או מהאלבום>" % " | ".join(x["name"] for x in R["albums"]))
        return
    say("בדרייב:%s" % ("" if R["rows"] else " לא נמצא"))
    for x in R["rows"][:25]:
        say("  %s  %s%s" % ("תיקייה https://drive.google.com/drive/folders/" + x["id"] if x.get("folder") else "drive:" + x["id"], x["name"], "" if x.get("folder") else " | %s%s" % (x["album"], " | שקט, בלי שירה" if x.get("calm") else "")))
    more = R.get("more", 0) + max(0, len(R["rows"]) - 25)
    if more:
        say("  ועוד %d. כדאי להוסיף מילה." % more)


def cmd_cover(a):
    p = ready(current(a.id))
    c = p.doc()["cover"]
    cands = list(dict.fromkeys([c["t"]] + c.get("cands", [])))[:10]
    if a.choice:
        with Busy(p):
            snap(p)
            f = Path(a.choice)
            if re.fullmatch(r"\d{1,2}", a.choice) and 1 <= int(a.choice) <= len(cands):
                p.apply({"op": "cover", "t": cands[int(a.choice) - 1]})
            elif re.fullmatch(r"\d+(\.\d+)?s", a.choice):                       # שנייה בסרטון המוכן
                p.apply({"op": "cover", "t": round(cuts.to_src(p.segs(), float(a.choice[:-1])), 3)})
            elif f.exists():
                rec = p.add_file(f, f.name)
                p.apply({"op": "cover", "photo": rec["id"]})
            else:
                raise ToolError("cover <מספר מהגיליון> | cover 12.5s | cover \"<קובץ תמונה>\"")
            say("השער עודכן. הוא נוצר מחדש ב-render.")
        return
    fr = p.frames(cands, 270)
    items = [(cv2.imdecode(np.fromfile(str(fr[t]), np.uint8), 1), "%d%s" % (k + 1, " (now)" if t == c["t"] and not c.get("photo") else "")) for k, t in enumerate(cands)]
    say("תמונות אפשריות לשער: %s" % montage(items, p.dir / "covers.jpg", cols=5, w=250))
    say("לבחירה: cover <מספר>. הטקסט של השער נמצא בקובץ העריכה.")


def final_sheet(p, vid, times=None, w=250):
    """גיליון מהסרטון המוכן: פריים מכל כתובית. בסרטון ארוך חלק מהן לא נכנסות, ואז כתוב אילו."""
    d, segs, out = p.doc(), p.segs(), []
    cap = cuts.caption_times(d["lines"], segs)
    total = cuts.total(segs)
    if times is None:
        times = [("%s" % i, (a + b) / 2) for i, a, b in cap]
        if len(times) > 23:                                # כל הכתוביות נבדקו בטקסט; כאן מספיק מבט, ובלי לדלג על התמונות
            pics = [(s + e) / 2 for _, s, e in moments.placed(d, segs)]
            keep = {int(k * len(times) / 23) for k in range(23)}
            out, times = [n for k, (n, _) in enumerate(times) if k not in keep], [q for k, q in enumerate(times) if k in keep]
            times = sorted(times + [("pic", t) for t in pics if all(abs(t - q) > 0.7 for _, q in times)], key=lambda x: x[1])
        times.append(("end", total - 0.15))
    got = shots(vid, [t for _, t in times], w * 2)
    near = lambda t: got[min(got, key=lambda q: abs(q - t))]  # noqa: E731
    say("להסתכל בעין: %s" % montage([(near(t), "%s %.1f" % (n, t)) for n, t in times], p.dir / "look.jpg", cols=6, w=w))
    if out:
        say("  לא נכנסו לגיליון: %s (לראות: look %s)" % (", ".join(out), " ".join(out[:4])))


def cmd_render(a):
    p, E = ready(current(a.id)), engine_()
    with Busy(p):
        if not p.segs():
            raise ToolError("כל הכתוביות מחוץ לסרטון")
        left = p.unseen()
        if left:
            wait = [i for i, m in pic_rows(p) if m["id"] in left]
            raise ToolError("יש תמונות שעוד לא נראו בעין: %s. קודם pics look, להסתכל בגיליון, ואז: pics ok %s" % (", ".join(wait), " ".join(wait)))
        t0 = time.time()
        try:
            working(p, lambda: E._render(p))
        except Exception as e:
            p.set(status="review", error=str(e)[:300])
            raise
        c = p.state["check"]
        say("מוכן אחרי %d שניות: %s" % (time.time() - t0, p.state["video"]))
        say("%.1f שניות, %sMB, עוצמה %s, שיא %s: %s" % (c["duration"], c["mb"], c["lufs"], c["peak"], "תקין" if c["ok"] else "העוצמה לא תקינה, לבדוק את הקול"))
        m = p.doc().get("music")
        if m:
            say("מנגינה: %s, %s. %s" % (music.title(m["name"]), music.NAMES[m["level"]], "נמדד בקובץ: שקטה מהדיבור ב-%d דציבלים" % c["tune"] if c.get("tune") else "! היא לא נמצאה בקובץ המוכן. להריץ render שוב"))
        say("שער: %s" % p.state["cover_file"])
        say("תיאורים: %s" % p.state["txt_file"])
        empty = [i for i, m in pic_rows(p) if not m.get("file")]
        if empty:
            say("רגעים שעוד בלי תמונה, ורואים בהם את הפנים: %s" % ", ".join(empty))
        final_sheet(p, p.state["video"])
        for w in lint(p):
            say("  ! " + w)


def cmd_look(a):
    p = ready(current(a.id))
    vid = p.state.get("video")
    if not vid or not Path(vid).exists():
        raise ToolError("עוד אין סרטון מוכן: render")
    if p.state.get("rendered_sig") != p.content_sig():
        say("(הסרטון המוכן ישן מהשינויים האחרונים)")
    cap = {i: (x + y) / 2 for i, x, y in cuts.caption_times(p.doc()["lines"], p.segs())}
    times = []
    for x in a.at:
        if x not in cap and not re.fullmatch(r"\d+(\.\d+)?", x):
            raise ToolError("look L6 12.5 ...: מספר כתובית או שנייה בסרטון")
        times.append((x if x in cap else "", cap.get(x) or float(x)))
    final_sheet(p, vid, times or None, 250 if not times else 420 if len(times) < 5 else 300)


def cmd_approve(a):
    p = ready(current(a.id))
    if p.state.get("rendered_sig") != p.content_sig():
        raise ToolError("יש שינויים שעוד לא בסרטון המוכן: קודם render")
    with Busy(p):
        _learn(p)
        _shelf(p)
        p.set(approved=True, approved_at=p.state.get("approved_at") or time.time())
        n = len(edits.corrections(p.doc()))
        say("אושר. %sהתמונות נשמרו לשימוש חוזר." % ("%d תיקוני מילים נלמדו לסרטונים הבאים. " % n if n else ""))


def cmd_list(a):
    cur = (read_json(WHERE, {}) or {}).get("pid")
    for p in project.all_projects():
        if not p.state.get("hidden"):
            say("%s %s  %s  %s" % ("*" if p.id == cur else " ", p.id, p.name, {"review": "בעריכה", "done": "מוכן", "error": "נעצר"}.get(p.state.get("status"), "לא הושלם") + (", מאושר" if p.state.get("approved") else "")))
    if SHARED != DATA:
        for d in sorted((SHARED / "projects").glob("*"), reverse=True)[:12]:
            s = read_json(d / "project.json", {}) or {}
            if s and not s.get("hidden"):
                say("  במערכת: %s  %s" % (s.get("name"), (s.get("sources") or [""])[0]))


def cmd_use(a):
    p = current(a.pid)
    write_json(WHERE, {"pid": p.id})
    say("עכשיו עובדים על: %s" % p.name)


def cmd_clean(a):
    """מוחק את קבצי העבודה של סרטון אחד שנערך מכאן. הצילום המקורי והסרטון המוכן לא נוגעים בהם."""
    p = current(a.pid)
    if p.state.get("status") != "done" and not a.force:
        raise ToolError("הסרטון הזה עוד לא הוכן. למחיקה בכל זאת: --force")
    with Busy(p):
        pass
    project._reg.pop(p.id, None)
    shutil.rmtree(p.dir, ignore_errors=True)
    say("נמחקו קבצי העבודה של: %s" % p.name)


def cmd_check(a):
    import importlib.util as iu
    import stage
    bad = []

    def row(name, ok, good="", fix="", must=True):
        say("%s %s%s" % ("✓" if ok else "✗" if must else "○", name, ": " + (good if ok else fix) if (good if ok else fix) else ""))
        if must and not ok:
            bad.append(name)
    say("מנוע: %s (%s)" % (APP, "המערכת המותקנת" if HOME else "העותק שמגיע עם הסקיל"))
    row("ffmpeg", Path(common.FFMPEG).exists(), fix="חסר ffmpeg")
    row("ספריות", all(iu.find_spec(m) for m in ("numpy", "PIL")), fix="חסרות numpy ו-Pillow")
    big, small = common.big_ear() and bool(iu.find_spec("faster_whisper")), (common.KIT / "ear.bin").exists()
    row("תמלול", big or small, "המודל העברי הגדול של ivrit.ai" if big else "המודל הקטן שבא עם הסקיל: בערך מילה מכל תשע צריכה תיקון, ולא כולן מסומנות", "חסר assets/ear.bin")
    row("לוגואים וגופן", bool(stage.logo_file("nogea")) and bool(stage.logo_file("chabad")) and any(common.FONTS.glob("*ubik*")), fix="חסרים הקבצים שבתיקיית assets")
    row("ניתוח דקדוקי", bool(iu.find_spec("torch")) and (common.MODELS / "dicta-joint").exists(), fix="חלוקת השורות לפי כללים בלבד; לעבור עליה בעין", must=False)
    row("ניקוי רעשים", Path(common.DEEPFILTER).exists(), fix="ניקוי בסיסי של ffmpeg", must=False)
    draw = bool(services.key()) or not common.LIGHT or reach()
    row("ציור תמונות", draw, "חשבון מחובר" if services.key() else "מתנדבים, כחצי שעה", "אין מכאן גישה. תמונות: רק קבצים שהמשתמש מצרף", must=False)
    if brand.own():
        say("לוגו ופרטים שהמשתמש שינה: " + ", ".join({**brand.MAIN, "hi": "צבע ההדגשה", "box": "רקע הכתובית", "corner": "הלוגו בפינה", "side": "הצד", "hats": "כיסוי ראש בתמונות", "tags": "האשטגים", "ending": "שורה קבועה"}[k] for k in brand.own()))
    say("סרטונים מוכנים: %s" % common.OUT_DIR)
    say("מנגינות: %s" % common.MUSIC_DIR)
    say("הכול מוכן לעבודה" if not bad else "חסר: " + ", ".join(bad))
    return 1 if bad else 0


def main(argv=None):
    q = argparse.ArgumentParser(prog="nogea", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = q.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, about, one=True):
        s = sub.add_parser(name, help=about)
        s.set_defaults(fn=fn)
        if one:
            s.add_argument("--id", help="סרטון מסוים, כשעובדים על כמה במקביל")
        return s
    cmd("check", cmd_check, "מה מותקן ומה חסר", False)
    s = cmd("open", cmd_open, "עיבוד של צילום גולמי עד קובץ העריכה", False)
    s.add_argument("video", nargs="+")
    s.add_argument("--name", help="שם הסרטון (ברירת המחדל: שם הקובץ)")
    s.add_argument("--parsha")
    s.add_argument("--again", action="store_true", help="להתחיל מחדש מהצילום")
    cmd("show", cmd_show, "כותב מחדש את קובץ העריכה")
    cmd("save", cmd_save, "מכניס את השינויים מקובץ העריכה").add_argument("--file")
    cmd("undo", cmd_undo, "מבטל את השמירה האחרונה")
    s = cmd("hear", cmd_hear, "איזה נוסח מתאים יותר לקול: hear L7 \"נוסח אחד\" \"נוסח שני\"")
    s.add_argument("line")
    s.add_argument("text", nargs="*")
    cmd("brand", cmd_brand, "לוגו, צבעים, האשטגים ושורה קבועה", False).add_argument("what", nargs="*")
    s = cmd("pics", cmd_pics, "מכין את התמונות; look / ok / again / still")
    s.add_argument("what", nargs="*")
    s.add_argument("--minutes", type=float, default=55)
    s = cmd("clips", cmd_clips, "הופך תמונות מאושרות לקטעי וידאו קצרים")
    s.add_argument("lines", nargs="*")
    s.add_argument("--minutes", type=float, default=20)
    cmd("tunes", cmd_tunes, "המנגינות שבתיקייה, וחיפוש ניגון בדרייב", False).add_argument("words", nargs="*")
    cmd("cover", cmd_cover, "בחירת התמונה של השער").add_argument("choice", nargs="?")
    cmd("render", cmd_render, "הסרטון הסופי, השער והתיאורים")
    cmd("look", cmd_look, "פריימים מהסרטון המוכן").add_argument("at", nargs="*")
    cmd("approve", cmd_approve, "המשתמש אישר: לומדים את התיקונים")
    cmd("list", cmd_list, "הסרטונים שנערכו מכאן ובמערכת", False)
    cmd("use", cmd_use, "מעבר לסרטון אחר", False).add_argument("pid")
    s = cmd("clean", cmd_clean, "מחיקת קבצי העבודה של סרטון", False)
    s.add_argument("pid")
    s.add_argument("--force", action="store_true")
    a = q.parse_args(argv)
    try:
        return a.fn(a) or 0
    except ToolError as e:
        say("✗ %s" % e)
        return 2
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # noqa: BLE001
        common.log_exc("chat " + a.cmd)
        say("✗ תקלה (%s: %s). הפירוט: %s" % (type(e).__name__, str(e)[:200], DATA / "log.txt"))
        return 3


if __name__ == "__main__":
    sys.exit(main())
