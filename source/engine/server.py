# -*- coding: utf-8 -*-
"""השרת המקומי של מסך הבדיקה. פתוח רק למחשב הזה (127.0.0.1)."""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import brand
import drive
import learn
import music
import net
import notes
import project
import services
import stage
from common import DATA, FONTS, LIBRARY, LIGHT, MUSIC_DIR, RAW_DIR, VIDEO_EXT, WEB, ToolError, log, log_exc, safe_name, save_settings, settings

TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8", ".ttf": "font/ttf", ".mp4": "video/mp4",
         ".jpg": "image/jpeg", ".png": "image/png", ".ico": "image/x-icon", ".svg": "image/svg+xml",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac"}
ENGINE = None
SEEN = {"t": 0.0, "n": 0}


def brief(p):
    s = p.state
    out = {k: s.get(k) for k in ("id", "name", "created", "status", "stage", "progress", "error", "approved", "parsha", "check", "seen", "rendered", "asleep", "failed")}
    was, now = s.get("p0") or 0, s.get("progress") or 0
    if s.get("status") in ("working", "rendering") and s.get("t0") and now - was >= 0.1:       # כמה זמן נשאר, בשניות
        out["left"] = round((time.time() - s["t0"]) * (1 - now) / (now - was))
    out["ready"] = p.has_doc()
    if out["ready"]:
        d = p.doc()
        out["rev"] = d["rev"]
        out["dirty"] = bool(s.get("rendered_sig")) and s["rendered_sig"] != p.content_sig()
        try:
            out["sig"], out["preview"], out["bed"] = p.sig(), p.preview_file(), p.bed()
        except Exception:  # noqa: BLE001
            out["sig"] = out["preview"] = out["bed"] = None
        out["cover_t"] = d["cover"].get("t", 1)
        out["check_words"] = sum(1 for l in d["lines"] if not l.get("cut") for w in l["words"] if w.get("sus") and not w.get("ok") and not w.get("u"))
        out["doubts"] = sum(1 for l in d["lines"] if not l.get("cut") and l.get("doubt"))
        n = out["check_words"] + out["doubts"]
        out["old_look"] = s.get("status") == "done" and (s.get("dress") or "") != brand.sig()          # הלוגו או הצבעים השתנו מאז שהסרטון הוכן
        out["warn"] = ("מקום אחד" if n == 1 else "%d מקומות" % n) if n and not s.get("approved") else ""
        out["pics"], out["making"], out["unseen"], out["offline"] = p.pics_rev, 0, 0, ENGINE.maker.offline()
        try:
            out["making"], out["unseen"] = making(p), len(p.unseen())
        except Exception:  # noqa: BLE001 – תמונות הן תוספת: תקלה בהן לא מפילה את המסך
            pass
    return out


def making(p):
    """כמה תמונות בדרך כרגע לסרטון הזה."""
    return sum(1 for _, j in ENGINE.maker.wanted(p) if j["st"] in ("wait", "asked")) if settings()["pics"] else 0


def pictures_of(p):
    """מה קורה עם כל תמונה, למסך."""
    on, J = settings()["pics"], p.pics()["jobs"]
    go = {m["id"] for m, j in ENGINE.maker.wanted(p) if j["st"] in ("wait", "asked")} if on else set()          # מה שבאמת בדרך
    wait = [J[k].get("left") or 0 for k in go if J[k]["st"] == "asked"]
    return {"on": on, "account": ENGINE.maker.cloud(), "offline": ENGINE.maker.offline(), "minutes": round(max(wait) / 60) if wait else 0,
            "clips": not services.resting("spaces"), "jobs": {k: {"st": j["st"], "go": int(k in go), "old": j.get("old"), "why": [w for w in j.get("why") or [] if re.search("[א-ת]", w)][:2]} for k, j in J.items()}}


def account():
    """מצב החשבון החינמי, בלי המפתח עצמו."""
    k = services.key()
    return {"set": bool(k), "id": "…" + k[0][-4:] if k else "", "bad": services.trouble["key"], "used": round(min(1.0, services.used().get("neurons", 0) / 10000), 2), "full": bool(services.resting("cloud")) and not services.trouble["key"]}


def full(p, info=None):
    d = p.doc()
    F = p.files()
    lib = {}
    for m in d["broll"]:
        rows = p.library_for(m)
        if rows:
            lib[m["id"]] = [{"file": r["file"], "name": r["name"], "kind": r["kind"], "from": r.get("from", "")} for r in rows[:4]]
    return {"state": brief(p), "doc": d, "timeline": p.timeline(), "files": F, "library": lib, "info": info or {}, "undo": len(p.undo_stack), "redo": len(p.redo_stack), "pics": pictures_of(p)}


def tunes():
    """מה שיש בתיקיית המנגינות, ומה נקבע לסרטונים הבאים."""
    rows, s = music.tunes(), settings().get("music")
    return {"rows": rows, "folder": MUSIC_DIR.name, "usual": s and dict(s, title=music.title(s["name"]), here=any(r["f"] == s["name"] for r in rows)), "quiet": music.quiet_days()}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Nogea"

    def log_message(self, *a):
        pass

    # ---------- עזר ----------
    def _ok_host(self):
        h = (self.headers.get("Host") or "").split(":")[0]
        return h in ("127.0.0.1", "localhost")

    def send(self, code, body, ctype="application/json; charset=utf-8", cache=None, extra=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache or "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_file(self, path, cache=None):
        path = Path(path)
        try:
            size = path.stat().st_size
            f = open(path, "rb")
        except OSError:
            return self.send(404, {"error": "לא נמצא"})
        with f:
            ctype = TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            a, b, code = 0, size - 1, 200
            m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
            if m and (m.group(1) or m.group(2)) and size:
                if m.group(1):
                    a = int(m.group(1))
                    b = min(size - 1, int(m.group(2))) if m.group(2) else size - 1
                else:
                    a = max(0, size - int(m.group(2)))
                if a > b:
                    return self.send(416, b"", ctype, extra={"Content-Range": "bytes */%d" % size})
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(b - a + 1 if size else 0))
            if code == 206:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
            self.send_header("Cache-Control", cache or "no-cache")
            self.end_headers()
            if self.command == "HEAD":
                return
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(262144, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 4_000_000:
            raise ToolError("יותר מדי נתונים")
        self.unread = 0
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

    def body_file(self, dst):
        left = int(self.headers.get("Content-Length") or 0)
        with open(dst, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    raise ToolError("ההעלאה נקטעה")
                left -= len(chunk)
                self.unread = left
                f.write(chunk)

    def _run(self, fn):
        try:
            if not self._ok_host():
                return self.send(403, {"error": "forbidden"})
            fn()
        except (ConnectionError, TimeoutError):
            pass
        except ToolError as e:
            self.send(400, {"error": str(e)})
        except (KeyError, ValueError, IndexError, StopIteration) as e:
            log_exc("request " + self.path)
            self.send(400, {"error": "הפעולה לא הצליחה, נסה שוב", "detail": repr(e)})
        except Exception:  # noqa: BLE001
            log_exc("request " + self.path)
            self.send(500, {"error": "משהו השתבש. השינויים הקודמים שמורים."})

    def do_HEAD(self):
        self._run(self._get)

    def do_GET(self):
        self._run(self._get)

    def do_POST(self):
        # כותרת מיוחדת: אתר אחר שפתוח בדפדפן לא יכול לשלוח לכאן פקודות
        if self.headers.get("X-App") != "nogea":
            self.close_connection = True
            return self.send(403, {"error": "forbidden"})
        self.unread = int(self.headers.get("Content-Length") or 0)
        self._run(self._post)
        while 0 < self.unread <= 50_000_000:           # תוכן שלא נקרא היה נדבק לבקשה הבאה באותו חיבור
            n = len(self.rfile.read(min(1 << 20, self.unread)))
            self.unread = self.unread - n if n else 0
        if self.unread:
            self.close_connection = True

    # ---------- קריאה ----------
    def _get(self):
        u = urlsplit(self.path)
        path, q = unquote(u.path), parse_qs(u.query)
        if path in ("/", "/index.html"):
            return self.send_file(WEB / "index.html")
        if path == "/api/state":
            SEEN["t"], SEEN["n"] = time.time(), SEEN["n"] + 1
            s, free = settings(), shutil.disk_usage(DATA).free
            return self.send(200, {"projects": [brief(p) for p in project.all_projects() if not p.state.get("hidden")], "approved": ENGINE.approved_count(),
                                   "hidden": [{"id": p.id, "name": p.name, "only": not ENGINE.footage(p)} for p in project.all_projects() if p.state.get("hidden")],
                                   "low": round(free / 1e9, 1) if free < (1e9 if LIGHT else 4e9) else 0,          # באתר הדפדפן מקצה מעט מקום, וסרטון צריך הרבה פחות
                                   "settings": {k: s[k] for k in ("mode", "review_first", "zoom", "pics")}, "raw": RAW_DIR.name, "brand": brand.state()})
        if path == "/api/account":
            return self.send(200, account())
        if path == "/api/dict":
            return self.send(200, {"items": learn.listing()})
        if path == "/api/notes":
            return self.send(200, notes.state())
        m = re.match(r"^/api/p/([\w-]+)$", path)
        if m:
            p = self._project(m.group(1))
            if not p.has_doc():
                return self.send(200, {"state": brief(p)})
            ENGINE.ensure_preview(p)
            return self.send(200, full(p))
        m = re.match(r"^/m/([\w-]+)/((?:edit-[\w-]+\.mp4)|(?:bed-\w+\.wav))$", path)
        if m:
            return self.send_file(self._project(m.group(1)).work / m.group(2), "max-age=86400")
        m = re.match(r"^/m/([\w-]+)/media/([\w.-]+)$", path)
        if m:
            return self.send_file(self._project(m.group(1)).media / m.group(2), "max-age=86400")
        m = re.match(r"^/m/([\w-]+)/frame$", path)
        if m:
            return self._frame(self._project(m.group(1)), float(q["t"][0]), min(1080, int(q.get("w", ["270"])[0])))
        m = re.match(r"^/out/([\w-]+)/(video|cover)$", path)
        if m:
            p = self._project(m.group(1))
            return self.send_file(p.state.get("video" if m.group(2) == "video" else "cover_file") or "x")
        if path == "/api/tunes":
            return self.send(200, tunes())
        if path == "/tune" and "g" in q:                # האזנה לניגון מהדרייב: מתחיל להתנגן כבר בזמן שהוא יורד
            return self._from_drive(q["g"][0], q["n"][0])
        if path == "/tune":                             # האזנה: מהתיקייה, או ניגון שהובא זמנית מהדרייב
            return self.send_file(music.playable(music.CACHE / re.fullmatch(r"g-\w+\.\w+", q["c"][0]).group(0) if "c" in q else music.find(q["f"][0])))
        if path == "/api/niggunim":
            t, d = q.get("q", [""])[0], q.get("d", [None])[0]
            at = drive.linked(t)
            return self.send(200, drive.search(album=int(d)) if d else (drive.one if at[1] else drive.listing)(at[0]) if at else drive.search(t))
        m = re.match(r"^/api/p/([\w-]+)/wave$", path)
        if m:
            p = self._project(m.group(1))
            f = p.media / p.doc()["music"]["file"]
            return self.send(200, {k: v for k, v in music.look(f, f.name).items() if k != "sig"})
        m = re.match(r"^/lib/([\w.-]+)$", path)
        if m:
            return self.send_file(LIBRARY / m.group(1), "max-age=86400")
        m = re.match(r"^/fonts/([\w.-]+)$", path)
        if m:
            return self.send_file(FONTS / m.group(1), "max-age=604800")
        m = re.match(r"^/logo/(nogea|chabad|anim|disc|chabad_cover)$", path)
        if m:
            f = stage.logo_file(m.group(1))
            return self.send_file(f, "max-age=86400" if q.get("v", ["0"])[0] != "0" else None) if f else self.send(404, {"error": "חסר לוגו"})
        m = re.match(r"^/([\w-]+\.(?:js|css|png|ico))$", path)
        if m:
            return self.send_file(WEB / m.group(1))
        self.send(404, {"error": "לא נמצא"})

    def _from_drive(self, fid, name):
        j = drive.job(fid, name)
        if j is None:
            return self.send_file(drive.cached(fid, name))
        with j:
            if not j.wait(1) or self.command == "HEAD":
                raise ToolError(j.err or "הניגון לא הגיע")
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(Path(name).suffix.lower(), "application/octet-stream"))
            if j.size:
                self.send_header("Content-Length", str(j.size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            at = 0
            while j.wait(at + 1):
                b = bytes(j.buf[at: at + 65536])
                self.wfile.write(b)
                at += len(b)

    def _project(self, pid):
        p = project.get(pid)
        if not p:
            raise ToolError("הסרטון לא נמצא")
        return p

    def _frame(self, p, t, w):
        self.send_file(p.frames([t], w)[t], "max-age=86400")

    # ---------- פעולות ----------
    def _post(self):
        u = urlsplit(self.path)
        path, q = unquote(u.path), parse_qs(u.query)
        SEEN["t"] = time.time()
        if path == "/api/upload":
            name = safe_name(Path(q["name"][0]).name, 120)
            if Path(name).suffix.lower() not in VIDEO_EXT:
                self.rfile.read(0)
                self.close_connection = True
                raise ToolError("זה לא קובץ סרטון")
            tmp = RAW_DIR / (".%s.part" % uuid.uuid4().hex)
            try:
                self.body_file(tmp)
                dst, k = RAW_DIR / name, 2
                while dst.exists():
                    dst = RAW_DIR / ("%s (%d)%s" % (Path(name).stem, k, Path(name).suffix))
                    k += 1
                os.replace(tmp, dst)
            finally:
                tmp.unlink(missing_ok=True)
            return self.send(200, {"ok": True, "name": dst.name})
        if path == "/api/open-raw":
            os.startfile(str(RAW_DIR))
            return self.send(200, {"ok": True})
        if path == "/api/go":                          # נפתח בדפדפן הרגיל של המשתמש. רק הכתובות האלה
            url = {"signup": "https://dash.cloudflare.com/sign-up/workers-and-pages", "token": "https://dash.cloudflare.com/?to=/:account/ai/workers-ai"}[self.body_json()["to"]]
            os.startfile(url)
            return self.send(200, {"ok": True})
        if path == "/api/settings":
            j = self.body_json()
            ok = {k: v for k, v in j.items() if (k == "mode" and v in ("auto", "review", "alone")) or (k in ("zoom", "pics") and isinstance(v, bool))}
            if "music" in j:
                m = j["music"]
                ok["music"] = m and {"name": music.find(m["name"]).relative_to(MUSIC_DIR.resolve()).as_posix(), "start": max(0.0, float(m["start"])), "level": m["level"] if m["level"] in music.LEVELS else "mid"}
            out = save_settings(ok)
            ENGINE.maker.wake()
            return self.send(200, out)
        if path == "/api/account":
            return self._account(self.body_json())
        if path == "/api/open-music":
            os.startfile(str(MUSIC_DIR))
            return self.send(200, {"ok": True})
        if path == "/api/tunes/add":
            name = Path(q["name"][0]).name
            tmp = DATA / ("up-%s.part" % uuid.uuid4().hex)
            try:
                self.body_file(tmp)
                f = music.keep(tmp, name)
            finally:
                tmp.unlink(missing_ok=True)
            return self.send(200, dict(tunes(), added=f))
        if path == "/api/niggun":                      # להאזין = עותק זמני; לבחור = נשמר בתיקיית המנגינות
            j = self.body_json()
            if j.get("keep"):
                f = drive.keep(str(j["id"]), str(j["file"]))
                return self.send(200, dict(tunes(), added=f))
            return self.send(200, {"c": drive.bring(str(j["id"]), str(j["file"])).name})
        if path == "/api/brand":                       # פרטים, חזרה למקור, או בלי הלוגו המונפש
            j = self.body_json()
            if "reset" in j:
                brand.reset(*j["reset"])
            if j.get("drop"):
                brand.drop(j["drop"])
            brand.details({k: v for k, v in j.items() if k in brand.DEFAULT})
            return self._brand()
        if path == "/api/brand/file":
            tmp = DATA / ("up-%s.part" % uuid.uuid4().hex)
            try:
                self.body_file(tmp)
                note = brand.put(q["kind"][0], tmp, Path(q["name"][0]).name)
            finally:
                tmp.unlink(missing_ok=True)
            return self._brand(note)
        if path == "/api/brand/skill":                 # אותו לוגו גם בצ'אט: קובץ סקיל מעודכן, והתיקייה נפתחת עליו
            subprocess.Popen('explorer /select,"%s"' % brand.pack())
            return self.send(200, {"ok": True})
        if path == "/api/dict":
            j = self.body_json()
            if j.get("remove"):
                learn.remove(j["remove"])
            elif j.get("wrong") and j.get("right"):
                learn.add(j["wrong"], j["right"])
            return self.send(200, {"items": learn.listing()})
        if path == "/api/notes":
            return self.send(200, notes.change(self.body_json()))
        m = re.match(r"^/api/p/([\w-]+)/(\w+)$", path)
        if not m:
            return self.send(404, {"error": "לא נמצא"})
        p, act = self._project(m.group(1)), m.group(2)
        if act == "upload":
            return self._upload(p, q)
        j = self.body_json()
        if act == "op":
            old = p.sig()
            info = p.apply(j)
            self._described(p, [j])
            self._show(p, old)
            return self.send(200, full(p, info))
        if act == "ops":            # החלון נסגר באמצע הקלדה: מה שנשאר בתור מגיע במכה אחת
            old = p.sig()
            for o in j["ops"][:200]:
                p.apply(o)
            self._described(p, j["ops"][:200])
            self._show(p, old)
            return self.send(200, {"ok": True})
        if act == "pic":
            return self._pic(p, j)
        if act == "assign":
            return self.send(200, full(p, p.assign_files(j["files"])))
        if act == "library":
            p.use_library(j["moment"], j["file"])
            return self.send(200, full(p))
        if act == "approve":
            shown = set(j.get("shown") or [])          # התמונות שהיו מול העיניים כשהוא אישר. תמונה שהגיעה אחר כך לא נכנסת לסרטון בלי שיראה אותה
            with p.lock:
                F = p.files()
                for m in list(p.doc()["broll"]):
                    f = F.get(m.get("file") or "") or {}
                    if f.get("ai") and not f.get("ok") and f["id"] not in shown and f.get("still") in shown:
                        p.place_ai(m["id"], f["still"], f["id"])          # הקטע הגיע כשהחלון כבר היה פתוח: נכנסת התמונה שהוא ראה ואישר
                        f = F[f["still"]]
                    if f.get("ai") and f["id"] in shown:
                        p.mark_file(f["id"], ok="user")
            ENGINE.approve(p.id)
        elif act == "retry":
            ENGINE.retry(p.id)
        elif act == "wake":
            ENGINE.wake(p.id)
        elif act == "unhide":
            p.set(hidden=False)
            if p.state.get("status") in ("queued", "working", "rendering"):
                ENGINE.resume(p)
            elif not p.has_doc():
                ENGINE.retry(p.id)
            elif p.state.get("asleep") and p.state.get("status") != "done":
                ENGINE.wake(p.id)
        elif act == "forget":
            ENGINE.forget(p.id)
            return self.send(200, {"ok": True})
        elif act == "seen":
            p.set(seen=True)
        elif act == "rename":
            name = safe_name(str(j["name"]))
            p.set(name=name, parsha=__import__("texts").find_parsha(name) or p.state.get("parsha"))
        elif act == "hide":
            ENGINE.drop(p.id)
            p.set(hidden=True)
        elif act == "open":
            out = p.state.get("out")
            if not out or not Path(out).exists():
                raise ToolError("התיקייה עוד לא קיימת")
            v = p.state.get("video")
            if v and Path(v).exists():
                subprocess.Popen('explorer /select,"%s"' % v)
            else:
                os.startfile(out)
        else:
            return self.send(404, {"error": "לא נמצא"})
        self.send(200, {"ok": True, "state": brief(p)})

    def _brand(self, note=""):
        """תשובה אחרי שינוי בלוגו או בפרטים. התיאורים של סרטונים שעוד מחכים לבדיקה מתעדכנים, חוץ ממה שהמשתמש כתב בעצמו."""
        for p in project.all_projects():
            if p.has_doc() and p.state.get("status") == "review" and not p.state.get("hidden"):
                p.retext()
                p.reprompt()
        self.send(200, dict(brand.state(), note=note))

    @staticmethod
    def _show(p, old):
        """התצוגה מתעדכנת אחרי שינוי בחיתוך, וגם כשנבחרה מנגינה או קטע אחר שלה."""
        if p.segs() and (p.sig() != old or p.lacks()):
            ENGINE.want_preview(p.id, p.sig() != old)

    @staticmethod
    def _described(p, ops):
        """התיאור של רגע השתנה: מכינים תמונה חדשה לפיו, אלא אם יש שם קובץ של המשתמש או שמתאים רק צילום אמיתי."""
        for mid in {o["id"] for o in ops if o.get("op") == "b_scene" and str(o.get("text", "")).strip()} if settings()["pics"] else ():
            m = next((m for m in p.doc()["broll"] if m["id"] == mid), None)
            if m and m.get("scene") and not m.get("real") and (not m.get("file") or p.files().get(m["file"], {}).get("ai")):
                ENGINE.maker.again(p, mid, new=True)

    def _pic(self, p, j):
        """תמונות שהמערכת יוצרת: אחרת / טובה / בלי תנועה."""
        do, mid = j["do"], j["id"]
        m = next(m for m in p.doc()["broll"] if m["id"] == mid)
        if do == "again":
            if m.get("real"):
                raise ToolError("כאן צריך צילום אמיתי")
            ENGINE.maker.again(p, mid)
        elif do == "good":
            p.mark_file(m["file"], ok="user")
        elif do == "calm":
            ENGINE.maker.calm(p, mid)
        else:
            raise ValueError("pic")
        self.send(200, full(p))

    def _account(self, j):
        """חיבור או ניתוק של חשבון התמונות החינמי. המפתח נשמר מוצפן במחשב הזה בלבד."""
        if j.get("forget"):
            services.forget_key()
            return self.send(200, account())
        acc, tok = services.tell_apart(str(j.get("a", "")), str(j.get("b", "")))
        if not acc or not tok:
            raise ToolError("צריך את שני הקודים: מספר החשבון (32 תווים) והמפתח" if not acc and not tok else "חסר מספר החשבון (Account ID)" if not acc else "חסר המפתח (API Token)")
        try:
            services.try_key(acc, tok)
        except services.Stop as e:
            if e.why not in ("quota", "away"):          # המפתח עצמו תקין
                raise ToolError({"key": "Cloudflare לא קיבל את הקודים. כדאי להעתיק את שניהם שוב", "busy": "השירות עמוס כרגע. נסה שוב בעוד דקה"}.get(e.why, "השירות לא ענה כמצופה. נסה שוב בעוד דקה")) from e
        except net.Offline as e:
            raise ToolError("אין כרגע חיבור לאינטרנט") from e
        services.save_key(acc, tok)
        ENGINE.maker.wake()
        self.send(200, account())

    def _upload(self, p, q):
        """תמונה או סרטון משלים. to = מזהה רגע, 'auto' לשיבוץ אוטומטי, או 'cover'."""
        name, to = safe_name(Path(q["name"][0]).name, 120), q.get("to", ["auto"])[0]
        tmp = DATA / ("up-%s.part" % uuid.uuid4().hex)
        try:
            self.body_file(tmp)
            rec = p.add_file(tmp, name)
        finally:
            tmp.unlink(missing_ok=True)
        if to == "cover":
            if rec["kind"] != "image":
                raise ToolError("לשער צריך תמונה")
            p.apply({"op": "cover", "photo": rec["id"]})
        elif to not in ("auto", "none"):
            p.apply({"op": "b_file", "id": to, "file": rec["id"]})
        self.send(200, dict(full(p), file=rec["id"]))


class Local(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 32

    def handle_error(self, request, client_address):
        """הדפדפן סוגר חיבורים באמצע (למשל בדילוג בסרטון) – זה תקין."""
        import sys
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            log_exc("connection")


def serve(engine, port=0, sock=None):
    """sock = שקע שכבר עונה לחלון מאז הלחיצה הכפולה (boot.py), והשרת ממשיך ממנו בלי להחמיץ אף פנייה."""
    global ENGINE
    ENGINE = engine
    s = Local(("127.0.0.1", port), Handler, bind_and_activate=sock is None)
    if sock is not None:
        s.socket.close()
        s.socket, s.server_address = sock, sock.getsockname()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    SEEN["t"] = time.time()
    log("server on", s.server_address[1])
    return s
