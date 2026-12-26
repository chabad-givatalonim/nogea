# -*- coding: utf-8 -*-
"""ניגונים מתיקייה ציבורית בדרייב: חיפוש לפי שם, האזנה והבאה של ניגון אחד שנבחר.
בלי חשבון ובלי מפתח: נשלח רק המספר של הקובץ. החיפוש עצמו נעשה במחשב, ברשימת השמות שנשמרה כאן (niggunim.json)."""
import hashlib
import html
import json
import os
import re
import threading
import time
from pathlib import Path

import music
import net
from common import AUDIO_EXT, VIDEO_EXT, ToolError, log, safe_name

NAMES = Path(__file__).with_name("niggunim.json")          # {"home": מספר התיקייה, "dirs": [אלבומים], "files": [[מספר, אלבום, שם]]}
CALM = ("פסנתר עם נשמה", "חליל עם נשמה", "סופט ואיזי", "חלילית")          # אלבומים של כלי נגינה בלי שירה: לא מתחרים בדיבור
ROW = re.compile(r'class="flip-entry" id="entry-([\w-]+)".*?<a href="([^"]+)".*?class="flip-entry-title">(.*?)</div>', re.S)
LINK = re.compile(r"(?:folders/|file/d/|[?&]id=)([\w-]{20,80})")
ID = re.compile(r"[\w-]{20,80}$")
SOUND = AUDIO_EXT | VIDEO_EXT
_jobs, _lock, _list, _newest = {}, threading.Lock(), {}, None


def _names():
    if not _list:
        try:
            j = json.loads(NAMES.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            j = {"home": "", "dirs": [], "files": [], "he": {}}
        _list.update(j, at={f[0]: k for k, f in enumerate(j["files"])}, key=[(plain(n + " " + j["he"].get(i, "")), plain(j["dirs"][d])) for i, d, n in j["files"]])
    return _list


def plain(s):
    """להשוואה: בלי ניקוד, גרשיים, סיומת וסימנים, ואותיות סופיות כמו רגילות."""
    s = re.sub(r"[\u0591-\u05c7'\"`´’‘”“׳״]", "", str(s).lower())
    return " ".join(re.sub(r"[^\w]|_", " ", re.sub(r"\.\w{2,4}$", "", s)).translate(str.maketrans("ךםןףץ", "כמנפצ")).split())


def _clean(s):
    """בשמות הקבצים קו תחתון עומד במקום גרש או גרשיים: חב_ד, לר_ הלל."""
    s = re.sub(r"(?<=[א-ת])_(?=[א-ת](?![א-ת]))", "״", s)
    s = re.sub(r"(?<=[א-ת])_(?=\s|$)", "׳", s)
    return re.sub(r"\s+", " ", re.sub(r"''|\"", "״", s.replace("_", " "))).strip()


def _album(d):
    """(המבצע, שם קצר לאלבום). הנתיב: סוג / מבצע / אלבום / חלק."""
    p = [_clean(x) for x in d.split(" / ")][1:] or [_clean(d)]
    while len(p) > 1 and re.fullmatch(r"[\d\s]+", p[-1]):
        p[-2:] = [p[-2] + " " + p[-1]]
    return re.split(r"\s*-\s+", p[0])[0], p[0] if len(p) == 1 else p[0] + " · " + p[-1]


def _title(n):
    """שם הניגון בלי מספר הרצועה ובלי סיומת."""
    s = _clean(re.sub(r"\s*\((?:fea|1\)).*$", "", Path(n).stem, flags=re.I))
    return re.sub(r"^\d{1,4}(?:[\s.\-]+|(?=[^\d\s]))(?=.*[^\W\d])", "", s).strip() or s


def _row(k):
    J = _names()
    i, d, n = J["files"][k]
    who, album = _album(J["dirs"][d])
    name = J["he"].get(i) or _title(n)
    return {"id": i, "name": name, "calm": int(any(c in J["dirs"][d] for c in CALM)), "file": (name if who in name else "%s - %s" % (name, who)) + Path(n).suffix.lower(), "album": album, "d": d}


def search(q="", album=None, limit=80):
    """{"rows": [...], "more": כמה עוד, "albums": [...]}. בלי מילים: האלבומים השקטים."""
    J = _names()
    if album is not None:
        hit = [k for k, f in enumerate(J["files"]) if f[1] == album]
        return {"title": _album(J["dirs"][album])[1], "rows": [_row(k) for k in hit[:200]], "more": 0}
    want = plain(q).split()
    if not want:
        dirs = [d for c in CALM for d, p in enumerate(J["dirs"]) if c in p and any(f[1] == d for f in J["files"])]
        return {"rows": [], "more": 0, "albums": [{"d": d, "name": _album(J["dirs"][d])[1], "n": sum(1 for f in J["files"] if f[1] == d)} for d in dirs], "all": len(J["files"])}
    hit = []
    for k, (n, p) in enumerate(J["key"]):
        if all(w in n or w in p for w in want):
            hit.append((-sum(w in n for w in want), -int(any(c in J["dirs"][J["files"][k][1]] for c in CALM)), k))
    hit.sort()
    return {"rows": [_row(k) for *_, k in hit[:limit]], "more": max(0, len(hit) - limit)}


def linked(text):
    """המספר שבקישור של דרייב, אם הודבק כזה."""
    m = LINK.search(text or "") if "google.com" in (text or "") else None
    return m and (m.group(1), "file/d/" in text)


def _page(url):
    try:
        code, b = net.fetch(url, timeout=25)
    except net.Offline as e:
        raise ToolError("אין כרגע חיבור לאינטרנט") from e
    if code != 200:
        raise ToolError("הקישור לא נפתח. התיקייה צריכה להיות פתוחה לכל מי שיש לו את הקישור")
    return b.decode("utf-8", "replace")


def listing(folder):
    """מה שיש עכשיו בתיקייה ציבורית אחרת, לפי קישור."""
    if not ID.match(folder):
        raise ToolError("הקישור לא תקין")
    s = _page("https://drive.google.com/embeddedfolderview?id=%s#list" % folder)
    rows, t, J = [], re.search(r"<title>(.*?)</title>", s, re.S), _names()
    for i, href, n in ROW.findall(s):
        n = html.unescape(re.sub(r"<[^>]+>", "", n)).strip()
        if "/folders/" in href:
            rows.append({"id": i, "name": n, "folder": 1})
        elif i in J["at"]:
            rows.append(_row(J["at"][i]))
        elif Path(n).suffix.lower() in SOUND:
            rows.append({"id": i, "name": _title(n), "file": _title(n) + Path(n).suffix.lower(), "album": ""})
    return {"title": html.unescape(t.group(1)).strip() if t else "", "rows": rows[:400], "more": 0}


def one(fid):
    """קישור לקובץ אחד: השם שלו, מתוך העמוד הציבורי."""
    if fid in _names()["at"]:
        return {"rows": [_row(_names()["at"][fid])], "more": 0}
    t = re.search(r'<meta property="og:title" content="([^"]+)"', _page("https://drive.google.com/file/d/%s/view" % fid))
    n = html.unescape(t.group(1)).strip() if t else "ניגון.mp3"
    if Path(n).suffix.lower() not in SOUND:
        raise ToolError("הקישור הוא לא לקובץ של מנגינה")
    return {"rows": [{"id": fid, "name": _title(n), "file": _title(n) + Path(n).suffix.lower(), "album": ""}], "more": 0}


class _Quit(Exception):
    """עברו להאזין לניגון אחר."""


class Job:
    """הורדה אחת. אפשר לנגן אותה תוך כדי, ואפשר לחכות שתסתיים; כשאף אחד כבר לא צריך אותה היא נעצרת."""

    def __init__(self, fid, dst):
        self.dst, self.buf, self.size, self.err, self.done, self.cv = dst, bytearray(), 0, "", False, threading.Condition()
        self.users, self.left = 0, time.time()
        threading.Thread(target=self._run, args=(fid,), daemon=True).start()

    def __enter__(self):
        with self.cv:
            self.users += 1
        return self

    def __exit__(self, *a):
        with self.cv:
            self.users, self.left = self.users - 1, time.time()

    def _run(self, fid):
        part = self.dst.with_name("%s.%d.part" % (self.dst.stem, time.time_ns() % 10 ** 9))
        try:
            for size, b in net.stream("https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t" % fid):
                if not self.buf and b[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
                    raise ToolError("הדרייב לא נותן כרגע להוריד את הניגון הזה. כדאי לנסות אחר, או לנסות שוב מאוחר יותר")
                with self.cv:
                    self.size = size
                    self.buf += b
                    self.cv.notify_all()
                    if not self.users and _newest is not self and time.time() - self.left > 1:
                        raise _Quit
            music.CACHE.mkdir(parents=True, exist_ok=True)
            part.write_bytes(self.buf)
            try:
                ok = music.probe(part)["has_audio"]
            except ToolError:
                ok = False
            if not ok:
                raise ToolError("מה שהגיע מהדרייב הוא לא מנגינה")
            os.replace(part, self.dst)
            music.sweep()
        except net.Offline as e:
            log("niggun %s cut at %d of %d: %s" % (fid, len(self.buf), self.size, e))
            self.err = "ההורדה מהדרייב נעצרה. כדאי לבדוק את החיבור לאינטרנט" if self.buf else "אין כרגע חיבור לאינטרנט"
        except ValueError:
            self.err = "הקובץ גדול מדי. כדאי להוריד אותו מהדרייב ולגרור לכאן"
        except (ToolError, _Quit, OSError) as e:
            self.err = str(e) or "ההורדה הופסקה"
        finally:
            part.unlink(missing_ok=True)
            with _lock:
                _jobs.pop(fid, None)
            with self.cv:
                self.done = True
                self.cv.notify_all()

    def wait(self, n):
        """עד שיש n בתים, או עד הסוף."""
        with self.cv:
            self.cv.wait_for(lambda: self.done or len(self.buf) >= n, 120)
            return len(self.buf) >= n


def cached(fid, name):
    """המקום של הניגון הזה בתיקייה הזמנית."""
    if not ID.match(fid):
        raise ToolError("הקישור לא תקין")
    ext = Path(name).suffix.lower()
    if ext not in SOUND:
        raise ToolError("הקובץ %s הוא לא מנגינה" % name)
    return music.CACHE / ("g-%s%s" % (hashlib.sha1(fid.encode()).hexdigest()[:16], ext))


def job(fid, name):
    """מתחיל להוריד, או מצטרף להורדה שכבר רצה. None = הניגון כבר כאן."""
    global _newest
    dst = cached(fid, name)
    with _lock:
        if fid not in _jobs and dst.exists():
            os.utime(dst)
            _newest = None
        else:
            if fid not in _jobs:
                _jobs[fid] = Job(fid, dst)
            _newest = _jobs[fid]
        return _newest


def bring(fid, name):
    """מוריד ניגון אחד לתיקייה הזמנית, ובודק שזו באמת מנגינה. מחזיר את הקובץ."""
    for _ in range(2):
        j = job(fid, name)
        if j is None:
            break
        with j:
            while not j.done:
                j.wait(1 << 40)
        if not j.err:
            break
        if j.err != "ההורדה הופסקה":                  # הופסקה כי עברו לאחר, בדיוק כשבחרו בזה: מתחילים שוב
            raise ToolError(j.err)
    return cached(fid, name)


def keep(fid, name):
    """הניגון שנבחר נשמר בתיקיית המנגינות, ומכאן הוא זמין גם בלי אינטרנט."""
    return music.keep(bring(fid, name), safe_name(Path(name).stem, 90) + Path(name).suffix.lower())
