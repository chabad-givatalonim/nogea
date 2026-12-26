# -*- coding: utf-8 -*-
"""המנוע: עוקב אחרי תיקיית הסרטונים, מריץ את השלבים אחד אחרי השני, ומכין את הסרטון הסופי.
כל שלב נשמר לדיסק; אם המחשב כבה באמצע – ממשיכים מאותה נקודה."""
import copy
import ctypes
import hashlib
import os
import shutil
import threading
import time
import traceback
from pathlib import Path

import numpy as np

import audio
import brand
import builder
import compose
import cover
import cuts
import lexicon
import media
import moments
import music
import pictures
import project
import stage
import texts
from common import (DATA, IMAGE_EXT, LIGHT, OUT_DIR, RAW_DIR, VIDEO_EXT, ToolError, big_ear, log, log_exc, read_json, run_worker, safe_name, settings, write_json)

SEEN = DATA / "seen.json"
STAGES = {"prepare": "מכין את הצילום", "voice": "מנקה את הקול", "asr": "מתמלל", "faces": "מאתר את הפנים", "doc": "חותך ומחלק לכתוביות",
          "preview": "מכין תצוגה", "pics": "מכין תמונות", "render": "מכין את הסרטון הסופי"}


def keep_awake(on):
    """לא נותנים למחשב להירדם באמצע עבודה (המסך כן יכול לכבות)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))
    except Exception:  # noqa: BLE001
        pass


class Engine:
    def __init__(self):
        self.q, self.cv = [], threading.Condition()
        self.now = None             # (kind, pid)
        self.cancel = threading.Event()
        self.stop = False
        self.sizes = {}
        self.bad = {}
        self.pv_lock, self.pv_want, self.pv_busy = threading.Lock(), {}, None
        self.maker = pictures.Maker(self)

    def start(self):
        for p in project.all_projects():
            if not p.state.get("hidden"):
                try:
                    self.resume(p)
                except OSError:                      # הדיסק מלא, למשל: סרטון אחד לא מונע מהמערכת לעלות
                    log_exc("resume")
                try:
                    if p.state.get("status") == "review" and p.has_doc() and not p.state.get("approved"):
                        if self.older(p):
                            log("the rules improved, building again:", p.name)
                            p.set(status="queued", again=True)
                            self.put("process", p.id)
                        elif p.refresh():
                            log("suggestions chosen again:", p.name)
                        p.reprompt()
                except Exception:  # noqa: BLE001 – הצעות ישנות לא עוצרות את הפתיחה של המערכת
                    log_exc("refresh")
        self.redo()
        for f in (self._loop, self._watch, self._previews):
            threading.Thread(target=f, daemon=True).start()
        self.maker.start()

    def redo(self):
        """תמונות שהוכנו לפני כלל חדש ועוד לא אושרו מוזמנות מחדש, פעם אחת. הקיימת נשארת במקומה עד שהחדשה מוכנה.
        redo.json = {סרטון: {רגע: {"en": תיאור מתוקן, "motion": תנועה}}}, או {} כשהתיאור בא מהמאגר."""
        f = DATA / "redo.json"
        if not f.exists() or not settings()["pics"]:
            return
        try:
            for pid, rows in (read_json(f, {}) or {}).items():
                p = project.get(pid)
                for mid, new in rows.items() if p and p.has_doc() else ():
                    if p.redraw(mid, **new):
                        log("a picture is made again:", p.name, mid)
                        self.maker.again(p, mid, new=True)
            f.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001 – תמונה היא תוספת, ולא עוצרת את הפתיחה של המערכת
            log_exc("redo")

    @staticmethod
    def older(p):
        """סרטון שמחכה לבדיקה, נבנה לפי כללים ישנים, והמשתמש עוד לא שינה בו כלום. קבצי העבודה קיימים, ולכן אין תמלול מחדש."""
        need = ("media.json", "master.mp4", "proxy.mp4", "voice_raw.wav", "voice_clean.wav", "env.npy", "islands.json", "asr.json", "faces.json")
        return p.state.get("rules", 0) < builder.RULES and not p.state.get("approved") and all((p.work / f).exists() for f in need) and p.untouched()

    def resume(self, p):
        """עבודה שנקטעה (המחשב נסגר, או שהסרטון הוסר מהרשימה והוחזר) ממשיכה."""
        s = p.state.get("status")
        if s in ("queued", "working"):
            p.set(status="queued")
            self.put("process", p.id)
        elif s == "rendering":
            p.set(progress=0.0)
            self.put("render", p.id)

    # ---------- תור ----------
    @staticmethod
    def keep(p, **kw):
        """רישום מצב שלא עוצר את המנוע: כשאין מקום בדיסק המצב נשאר בזיכרון, ונשמר בפעם הבאה."""
        try:
            p.set(**kw)
        except OSError:
            log_exc("state")

    @staticmethod
    def room(need):
        """מוודא מראש שיש מקום בדיסק, במקום להיתקע באמצע."""
        free = shutil.disk_usage(DATA).free
        if free < need:
            raise ToolError("אין מספיק מקום בדיסק (נשארו %.1f ג'יגה). כדאי לפנות מקום ואז ללחוץ \"נסה שוב\"." % (free / 1e9))

    @staticmethod
    def footage(p):
        """הצילום המקורי עדיין בתיקייה, והוא אותו צילום ולא קובץ חדש שקיבל את השם שלו."""
        sig = set((p.state.get("sig") or "").split("|"))
        try:
            return bool(p.state.get("sources")) and all("%s:%d" % (Path(f).name, Path(f).stat().st_size) in sig for f in p.state["sources"])
        except OSError:
            return False

    PRIO = {"render": 0, "process": 1}

    def put(self, kind, pid):
        with self.cv:
            if (kind, pid) not in self.q:
                self.q.append((kind, pid))
                self.q.sort(key=lambda j: self.PRIO[j[0]])
            self.cv.notify_all()

    def drop(self, pid):
        with self.cv:
            self.q = [j for j in self.q if j[1] != pid]
            if self.now and self.now[1] == pid:
                self.cancel.set()

    def busy(self):
        with self.cv:
            if self.now or self.q or self.pv_busy:
                return True
        return self.maker.busy()

    def _loop(self):
        while not self.stop:
            with self.cv:
                while not self.q and not self.stop:
                    self.cv.wait(2)
                if self.stop:
                    return
                self.now = self.q.pop(0)
                self.cancel.clear()
            kind, pid = self.now
            p = project.get(pid)
            keep_awake(True)
            try:
                if p:
                    getattr(self, "_" + kind)(p)
            except Exception as e:  # noqa: BLE001 – שגיאה בסרטון אחד לא עוצרת את המערכת
                if self.cancel.is_set() or self.stop:
                    log("cancelled", kind, p.name if p else pid)
                else:
                    log_exc("%s %s" % (kind, p.name if p else pid))
                    if p:
                        msg = str(e) if isinstance(e, ToolError) and "א" <= str(e)[:1] <= "ת" else "משהו השתבש בשלב: %s" % (p.state.get("stage") or STAGES.get(kind, "הכנה"))
                        if shutil.disk_usage(DATA).free < 3e8:
                            msg = "נגמר המקום בדיסק. כדאי לפנות מקום ואז ללחוץ \"נסה שוב\"."
                        self.keep(p, status="error", error=msg[:300], failed=kind, trace=traceback.format_exc()[-1500:])
            finally:
                keep_awake(False)
                with self.cv:
                    self.now = None

    # ---------- מעקב אחרי תיקיית הסרטונים ----------
    def _watch(self):
        tidy = 0
        while not self.stop:
            try:
                self.scan()
                if time.time() - tidy > 86400:
                    tidy = time.time()
                    self.tidy()
                    stage.sweep()
                    pictures.sweep()
                    for f in RAW_DIR.glob(".*.part"):           # העלאה שנקטעה
                        if time.time() - f.stat().st_mtime > 86400:
                            f.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                log_exc("watch")
            time.sleep(2.5)

    @staticmethod
    def sig_of(files):
        return "|".join("%s:%d" % (f.name, f.stat().st_size) for f in files)

    def scan(self):
        if not RAW_DIR.exists():
            RAW_DIR.mkdir(parents=True, exist_ok=True)
        seen = read_json(SEEN, {}) or {}
        items = []
        for e in sorted(RAW_DIR.iterdir(), key=lambda e: e.stat().st_mtime):
            if e.name.startswith((".", "~")):
                continue
            if e.is_dir():
                vids = sorted((f for f in e.iterdir() if f.suffix.lower() in VIDEO_EXT), key=lambda f: f.name)
                pics = sorted((f for f in e.iterdir() if f.suffix.lower() in IMAGE_EXT), key=lambda f: f.name)
                if vids:
                    items.append((e.name, vids, pics))
            elif e.suffix.lower() in VIDEO_EXT:
                items.append((e.stem, [e], []))
        here = {self.sig_of(v) for _, v, _ in items}
        if self._moved(seen, items, here):
            write_json(SEEN, seen, backup=True)
        # סרטון שהוסר מהרשימה וגם מהתיקייה: אם יוחזר לתיקייה – מתחילים אותו מחדש
        gone = [s for s, pid in seen.items() if s not in here and (lambda p: p is None or p.state.get("hidden"))(project.get(pid))]
        if gone:
            for s in gone:
                seen.pop(s)
            write_json(SEEN, seen, backup=True)
        for name, vids, pics in items:
            # תיקייה: הסרטונים עם דיבור הם הצילום, והשאר הם חומר משלים
            sig = self.sig_of(vids)
            if sig in seen and project.get(seen[sig]):
                continue
            key = str(vids[0])
            last = self.sizes.get(key)
            self.sizes[key] = (sig, time.time())
            if not last or last[0] != sig:
                continue                       # עוד מועתק – נחכה לסיבוב הבא
            try:
                for f in vids + pics:
                    with open(f, "rb") as h:
                        h.read(16)
                infos = [(f, media.probe(f)) for f in vids]
                if any(i["duration"] <= 0 for _, i in infos):
                    raise ToolError("not ready")
            except (OSError, ToolError) as e:
                # קובץ נעול עדיין מועתק מהטלפון: מחכים לו עד עשר דקות. קובץ שנפתח ואינו תקין – כמה ניסיונות ודי
                self.bad[sig] = self.bad.get(sig, 0) + (0.025 if isinstance(e, PermissionError) else 1)
                if self.bad[sig] >= 6:
                    log("cannot read", name, e)
                    p = project.create(name, vids, sig)
                    p.set(status="error", error="לא הצלחתי לפתוח את הקובץ. כדאי להעתיק אותו שוב מהטלפון.")
                    seen[sig] = p.id
                    write_json(SEEN, seen, backup=True)
                continue
            before = project.all_projects()
            same = next((p for p in before if p.state.get("sig") == sig and not p.state.get("hidden")), None)
            if same:                           # כבר ברשימה (המחשב כבה בדיוק ברגע הקליטה)
                seen[sig] = same.id
                write_json(SEEN, seen, backup=True)
                continue
            for p in before:                   # הועתק שוב אחרי שההעתק הקודם היה פגום
                if p.state.get("status") == "error" and not p.has_doc() and p.name == safe_name(name) and not p.state.get("hidden"):
                    p.set(hidden=True)
            talk = [f for f, i in infos if i["has_audio"]]
            if not talk:
                talk = [f for f, _ in infos][:1]
            extra = [f for f, i in infos if f not in talk] + pics
            p = project.create(name, talk, sig, extra)
            seen[sig] = p.id
            write_json(SEEN, seen, backup=True)
            log("new video", name, len(talk), "files", len(extra), "extras")
            self.put("process", p.id)

    def _moved(self, seen, items, here):
        """צילום שקיבל שם חדש או עבר לתיקייה אחרת הוא אותו סרטון: מעדכנים איפה הוא, ולא מתחילים מחדש."""
        def sizes(sig):
            return {x.rsplit(":", 1)[0]: int(x.rsplit(":", 1)[1]) for x in sig.split("|")}
        changed = False
        for name, vids, pics in items:
            sig = self.sig_of(vids)
            old = sig if sig in seen else next((s for s in seen if s not in here and sorted(sizes(s).values()) == sorted(sizes(sig).values())), None)
            p = project.get(seen[old]) if old else None
            src = p.state.get("sources") or [] if p else []
            if not src or self.footage(p):
                continue
            was, now, pic = sizes(old), {f.stat().st_size: f for f in vids}, {f.name: f for f in vids + pics}
            new = [str(now.get(was.get(Path(s).name), s)) for s in src]
            if not all(Path(s).exists() for s in new):
                continue
            if old != sig:
                seen[sig] = seen.pop(old)
                changed = True
            first = Path(src[0])
            p.set(sources=new, sig=sig, extra=[str(pic.get(Path(x).name, x)) for x in p.state.get("extra", [])])
            if not p.state.get("approved") and p.name in (safe_name(first.stem), safe_name(first.parent.name)):
                p.set(name=safe_name(name), parsha=texts.find_parsha(name) or p.state.get("parsha"))
            log("moved", first.name, "->", name)
        return changed

    REMADE = ("proxy.mp4", "voice_clean.wav", "islands.json")          # נבנים מחדש מהעותק שלנו
    COPY = ("master.mp4", "voice_raw.wav")                             # העותק עצמו: נבנה מחדש רק מהצילום

    def tidy(self, days=45):
        """פינוי מקום: קבצי העבודה הגדולים של סרטונים ישנים. הצילום, התיקונים והסרטון המוכן נשארים,
        ואם פותחים סרטון כזה לעריכה – קבצי העבודה נבנים מחדש. כשהצילום כבר לא בתיקייה, העותק שלנו הוא היחיד ולכן נשאר."""
        music.sweep()
        for p in project.all_projects():
            s = p.state
            age = (time.time() - max(s.get("rendered") or 0, s.get("created") or 0, s.get("woken") or 0)) / 86400
            if age < days or s.get("asleep") or not (s.get("status") == "done" or s.get("hidden")) or (self.now and self.now[1] == p.id):
                continue
            if not s.get("hidden") and s.get("rendered_sig") != p.content_sig():
                continue                           # יש תיקונים שעוד לא נכנסו לסרטון
            names = self.REMADE + (self.COPY if self.footage(p) else ())
            p.set(asleep=True)
            for f in [p.work / n for n in names] + list(p.work.glob("edit-*")) + list(p.work.glob("bed-*")) + list(p.work.glob("*.part*")):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
            shutil.rmtree(p.work / "final", ignore_errors=True)
            log("tidy", p.name)

    def wake(self, pid):
        """סרטון ישן נפתח שוב לעריכה."""
        p = project.get(pid)
        p.set(status="queued", stage="", progress=0, error="", hidden=False, waking=True)
        self.put("process", pid)

    def forget(self, pid):
        """מחיקה לתמיד של סרטון שהוסר מהרשימה והצילום שלו כבר לא בתיקייה. הסרטון המוכן נשאר בתיקייה שלו."""
        p = project.get(pid)
        if not p or not p.state.get("hidden"):
            raise ToolError("אפשר למחוק רק סרטון שהוסר מהרשימה")
        if self.footage(p):
            raise ToolError("הצילום עוד בתיקיית הסרטונים הגולמיים. אחרי שיימחק משם, אפשר למחוק גם כאן")
        self.drop(pid)
        for _ in range(100):
            if not (self.now and self.now[1] == pid) and self.pv_busy != pid:
                break
            time.sleep(0.1)
        project.forget(pid)
        log("forgotten", p.name)

    # ---------- עיבוד ----------
    def _step(self, p, key, a, b):
        if p.state.get("p0") is None:              # מכאן נמדד הזמן שנשאר, גם כשממשיכים עבודה שנעצרה באמצע
            p.soft(p0=a, t0=time.time())
        p.set(status="working" if not p.has_doc() or p.state.get("status") != "review" else p.state["status"], stage=STAGES[key], progress=a)

        def cb(x):
            p.soft(progress=round(a + (b - a) * max(0.0, min(1.0, x)), 3))
        return cb

    def _worker(self, script, args, cb=None, scale=None, timeout=3600):
        def line(s):
            q = s.split()
            if cb and len(q) == 3 and q[0] == "P":
                try:
                    cb(scale(q[1], float(q[2])) if scale else float(q[2]))
                except ValueError:
                    pass
        run_worker(script, args, on_line=line, timeout=timeout, cancelled=lambda: self.cancel.is_set() or self.stop)

    def _faces(self, video, out, rate, cb=None):
        """איתור הפנים משפר את התקריב ואת בחירת השער, אבל הוא לא תנאי: אם הכלי נכשל ממשיכים בלעדיו."""
        try:
            self._worker("w_faces.py", [video, out, rate], cb)
        except ToolError as e:
            if self.cancel.is_set() or self.stop:
                raise
            log("faces fallback:", e)
            write_json(out, {"samples": []})

    @staticmethod
    def _heal(W):
        """אחרי כיבוי פתאומי: קובץ עבודה שלא נשמר עד הסוף נמחק, ונבנה מחדש."""
        frames = (read_json(W / "media.json", {}) or {}).get("frames", -9)

        def whole(f):
            try:
                if f.suffix == ".mp4":
                    return abs(media.probe(f).get("nb_frames", 0) - frames) <= 2
                x = np.load(f) if f.suffix == ".npy" else media.read_wav(f)[0]
                return len(x) > 0 and float(np.abs(x).max()) > 0
            except Exception:  # noqa: BLE001
                return False
        for name, base in (("master.mp4", "media.json"), ("voice_raw.wav", "media.json"), ("voice_clean.wav", "islands.json"), ("env.npy", "islands.json"), ("proxy.mp4", "")):
            f = W / name
            if f.exists() and not whole(f):
                log("rebuilding", name)
                f.unlink()
                if base:
                    (W / base).unlink(missing_ok=True)
        for f in list(W.glob("*.part*")) + list(W.glob("part0*")):
            f.unlink(missing_ok=True)

    def _process(self, p):
        W = p.work
        W.mkdir(parents=True, exist_ok=True)
        self._heal(W)
        t0 = time.time()
        p.soft(p0=None)
        srcs = p.state["sources"]
        # 1. עותק עבודה
        if not (W / "media.json").exists() or not (W / "master.mp4").exists():
            cb = self._step(p, "prepare", 0.0, 0.14)
            if not self.footage(p):
                raise ToolError("הצילום המקורי לא נמצא בתיקייה. החזר אותו ונסה שוב.")
            self.room(4e8 + 2.5 * sum(Path(s).stat().st_size for s in srcs))
            fx = {}
            for s in srcs:
                i = media.probe(s)
                if i["has_video"] and i["width"] / max(1, i["height"]) > 0.62:
                    self._faces(s, W / "src_faces.json", "count:12")
                    tr = compose.face_track(read_json(W / "src_faces.json"))
                    fx[str(s)] = float(np.median(tr[1][:, 0])) if tr else 0.5
            (W / "media.json").unlink(missing_ok=True)
            m = media.make_master(srcs, W, fx, cb)
            write_json(W / "media.json", m)
        m = read_json(W / "media.json")
        # 2. קול
        if not (W / "islands.json").exists() or not (W / "voice_clean.wav").exists():
            self._step(p, "voice", 0.14, 0.19)
            media.clean_voice(W)
            isl = builder.voice_map(W)
            if not isl:
                raise ToolError("לא שמעתי דיבור בסרטון הזה")
        # 3. תמלול
        if not (W / "asr.json").exists():
            cb = self._step(p, "asr", 0.19, 0.78)
            if big_ear():
                self._worker("w_asr.py", [W], cb, lambda s, v: {"load": 0.03, "full": 0.06 + 0.35 * v, "pieces": 0.41 + 0.45 * v, "look": 0.86 + 0.14 * v}.get(s, 1.0))
            else:
                self._worker("w_ear.py", [W], cb, lambda s, v: {"load": 0.05, "full": 0.15 + 0.7 * v, "look": 0.85 + 0.15 * v}.get(s, 1.0))
        # 4. פנים
        if not (W / "proxy.mp4").exists():
            self._step(p, "faces", 0.78, 0.83)
            media.make_proxy(W)
        if not (W / "faces.json").exists():
            self._faces(W / "proxy.mp4", W / "faces.json", "2", self._step(p, "faces", 0.83, 0.89))
        # 5. המסמך – פעם אחת בלבד
        again = bool(p.state.get("again") and p.has_doc())           # סרטון שמחכה לבדיקה, אחרי שיפור של הכללים
        if not p.has_doc() or again and p.untouched():
            self._step(p, "doc", 0.89, 0.96)
            try:
                ana, doc = builder.build(W, m["frames"], read_json(W / "faces.json"), p.name, p.state.get("parsha"))
                if not any(not l.get("cut") for l in doc["lines"]):
                    raise ToolError("לא מצאתי בסרטון דיבור ברור")
                if again:
                    log("built again:", p.name, "changed" if p.improve(ana, doc) else "the same")
                else:
                    m = music.usual(p)
                    if m:
                        doc["music"] = m
                    p.init_doc(ana, doc)
            except Exception:
                if not again or self.cancel.is_set() or self.stop:
                    raise
                log_exc("building again")                             # המסמך הקודם תקין, והוא נשאר
            p.set(rules=builder.RULES)                                # גם אחרי בנייה שנכשלה: לא מנסים שוב בכל פתיחה
        if not p.state.get("ideas"):
            ana = p.analysis()
            if ana.get("parsha") and not p.state.get("parsha"):
                p.set(parsha=ana["parsha"])
            self._rename(p)
            p.first_ideas()
            p.set(ideas=True)
        # 6. תצוגה
        cb = self._step(p, "preview", 0.96, 1.0)
        self.make_preview(p, cb)
        try:
            c = p.doc()["cover"]                 # תמונות השער מוכנות מראש, כדי שהלשונית תיפתח מיד
            p.frames([c["t"]] + list(c.get("cands", [])), 270)
            p.frames([c["t"]], 1080)
        except Exception:  # noqa: BLE001
            log_exc("cover frames")
        log("ready", p.name, "in %.0fs" % (time.time() - t0))
        if p.state.get("waking"):
            go = p.state.get("then") == "render"          # "הכן מחדש" על סרטון ישן: קבצי העבודה חזרו, וממשיכים ישר לסרטון
            p.set(status="review", stage="", progress=1, waking=False, asleep=False, then=None, woken=time.time())
            if go:
                self._render(p)
        elif again or self.needs_review(p):
            self._extras(p)
            p.set(status="review", stage="", progress=1, seen=False, again=False)
            self.maker.wake()
        else:
            self._extras(p)
            p.soft(p0=None)                                # הזמן שנשאר נמדד מחדש: מכאן מחכים רק לתמונות
            self.maker.finish(p, tick=self._step(p, "pics", 0.0, 1.0))
            if self.cancel.is_set():
                raise ToolError("בוטל")
            self._from_shelf(p)
            self._render(p)

    def _rename(self, p):
        """שם של קובץ מהטלפון (20261223_143245) מוחלף במשפט הפתיחה."""
        letters = sum(c.isalpha() and ("א" <= c <= "ת") for c in p.name)
        if letters >= 4:
            return
        words = " ".join(w["t"] for w in p.doc()["cover"]["words"])
        if words:
            p.set(name=safe_name(words, 60))

    @staticmethod
    def approved_count():
        return sum(1 for p in project.all_projects() if p.state.get("approved"))

    def needs_review(self, p):
        s = settings()
        if s["mode"] == "review":
            return True
        if any(lexicon.foul(w["t"]) and not w.get("u") and not w.get("ok") for l in p.doc()["lines"] if not l.get("cut") for w in l["words"]):
            log("held for a look: a word that needs a human eye")          # גם כשעובדים לבד
            return True
        if s["mode"] == "alone":
            return False
        return self.approved_count() < s["review_first"]

    # ---------- תצוגה מקדימה ----------
    def make_preview(self, p, cb=None):
        out = self._make_preview(p, cb)
        m = copy.deepcopy(p.doc().get("music"))
        if m:
            segs = p.segs()
            try:
                music.bed(p, m, segs)
            except (ToolError, OSError) as e:      # המסך מראה למה, והסרטון עצמו מוכן לעריכה גם בלי המנגינה
                p.bed_err = (music.key(m, segs), str(e) if isinstance(e, ToolError) else "המנגינה לא נפתחה. כדאי לבחור אותה שוב")
                log("tune:", e)
        return out

    def _make_preview(self, p, cb=None):
        sig = p.sig()
        out = p.work / ("edit-%s.mp4" % sig)
        if out.exists():
            os.utime(out)
            return out
        segs = p.segs()
        wav, tmp = p.work / ("edit-%s.wav" % sig), p.work / ("edit-%s.part.mp4" % sig)
        audio.build(p.work, segs, p.analysis()["islands"], wav, settings()["loudness"])
        plan = compose.zoom_plan(segs, read_json(p.work / "faces.json"), settings()["zoom"])
        try:
            compose.render(p.work / "proxy.mp4", (540, 960), segs, wav, tmp, plan=plan, preview=True, on_progress=cb)
            os.replace(tmp, out)
        finally:
            for f in (tmp, wav):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
        # כמה תצוגות אחרונות נשארות, כדי שביטול פעולה יוצג מיד
        old = sorted((f for f in p.work.glob("edit-*.mp4") if f != out and ".part" not in f.name), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in old[4:]:
            try:
                f.unlink()
            except OSError:
                pass                          # הדפדפן עוד מנגן אותו; יימחק בפעם הבאה
        return out

    def want_preview(self, pid, again=True):
        """again = שינוי חדש: ממתינים רגע, אולי יבוא עוד אחד. בלי זה, המתנה שכבר התחילה לא מתארכת."""
        with self.pv_lock:
            if again or pid not in self.pv_want:
                self.pv_want[pid] = time.time()

    def ensure_preview(self, p):
        """המסך נפתח ואין תצוגה מעודכנת (למשל המחשב כבה באמצע): מכינים אותה."""
        if p.has_doc() and p.segs() and p.lacks() and self.pv_busy != p.id and p.state.get("status") in ("review", "done", "error"):
            with self.pv_lock:
                self.pv_want.setdefault(p.id, 0.0)

    def _previews(self):
        while not self.stop:
            time.sleep(0.25)
            with self.pv_lock:
                due = [k for k, t in self.pv_want.items() if time.time() - t > 0.7]
                pid = due[0] if due else None
                if pid:
                    self.pv_want.pop(pid)
            if not pid:
                continue
            p = project.get(pid)
            self.pv_busy = pid
            try:
                if p and p.has_doc() and p.segs():
                    self.make_preview(p)
            except Exception:  # noqa: BLE001
                log_exc("preview")
            finally:
                self.pv_busy = None

    def _extras(self, p):
        """קבצים שהגיעו בתיקייה של הסרטון."""
        if p.state.get("extras_done"):
            return
        ids = []
        for f in p.state.get("extra", []):
            try:
                ids.append(p.add_file(f, Path(f).name)["id"])
            except (ToolError, OSError) as e:
                log("extra:", e)
        if ids:
            p.assign_files(ids)
        p.set(extras_done=True)

    def _from_shelf(self, p):
        """סרטון שיוצא לבד: מה שכבר אושר בסרטון קודם לאותו מושג. צילום אמיתי (הרבי) תמיד; תמונה אחרת רק כשאין כרגע מי שיצייר חדשה, ולא אותה תמונה שבוע אחרי שבוע."""
        new = settings()["pics"] and self.maker.painter()
        for m in list(p.doc()["broll"]):
            row = None if m.get("file") or m.get("noai") or (new and not m.get("real")) else next(iter(p.shelf(m)), None)
            if row and (m.get("real") or time.time() - row.get("used", 0) > 13 * 86400):
                try:
                    p.place_ai(m["id"], p.from_library(row)["id"])
                except Exception as e:  # noqa: BLE001
                    log("library:", e)

    # ---------- הסרטון הסופי ----------
    def _render(self, p):
        t0 = time.time()
        p.set(status="rendering", stage=STAGES["render"], progress=0.0, error="", t0=t0, p0=0.0)
        S = settings()
        with p.lock:
            rendered_sig = p.content_sig()
            d = copy.deepcopy(p.doc())
            segs = list(p.segs())
        W, m = p.work, read_json(p.work / "media.json")
        if not (W / "master.mp4").exists():
            raise ToolError("קובץ העבודה חסר")
        lack = [n for k, n in (("nogea", "נוגע בפרשה"), ("chabad", "חב\"ד")) if not stage.logo_file(k)]
        if lack:
            raise ToolError("חסר הלוגו של %s בתיקייה \"לוגו לסרטון\". כדאי להחזיר אותו ואז ללחוץ \"נסה שוב\"." % " ושל ".join(lack))
        dress, corner = brand.sig(), brand.get("corner")
        self.room(3e8)
        total = cuts.total(segs)
        by = {l["id"]: l for l in d["lines"]}
        tmp = W / "final"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir()
        wav = tmp / "voice.wav"
        bed = None
        if d.get("music"):
            try:
                bed = music.bed(p, d["music"], segs), music.gain(d["music"])
            except (ToolError, OSError) as e:
                if not d["music"].get("auto"):
                    raise
                log("usual tune:", e)                      # מנגינה קבועה שלא נפתחה לא עוצרת סרטון שיוצא לבד
        level = audio.build(W, segs, p.analysis()["islands"], wav, S["loudness"], bed)
        p.soft(progress=0.06)
        F, br = p.files(), []
        d["broll"] = [mm for mm in d["broll"] if p.sure(mm, F)]
        for n, (mm, s, e) in enumerate(moments.placed(d, segs)):
            r = F.get(mm["file"])
            if r and (p.media / r["file"]).exists():
                br.append({"file": p.media / r["file"], "start": s, "end": e, "focus": mm.get("focus"), "n": n})
        with stage.Stage() as st:
            times = cuts.caption_times(d["lines"], segs)
            end = cuts.logos_at(total, times)
            layers = [compose.Layer(*st.corner(d.get("side", "right")), 0, end + 0.2, 0, 0.2)] if corner else []
            for i, a, b in times:
                if by[i]["words"]:
                    layers.append(compose.Layer(*st.caption([{k: w.get(k, 0) for k in ("t", "h", "g")} for w in by[i]["words"]], int(S["caption_y"] * 1920)), a, b, 0.0 if a <= 0 else 0.09))
            card, disc, box = st.closing(d.get("side", "right"))
            layers.append(compose.Layer(*card, end, total + 9, 0.25))
            anim = stage.anim_info()
            try:
                last = compose.Anim(anim, disc, box, end, total) if anim else None
            except (ToolError, OSError) as e:             # קובץ לוגו מונפש שלא נפתח: הלוגו הרגיל במקומו
                log("logo clip:", e)
                last, disc = None, st.closing(d.get("side", "right"), still=True)[1]
            layers.append(last or compose.Layer(*disc, end, total + 9, 0.25))
            cov = self.cover_png(p, st, d)
        p.soft(progress=0.14)
        plan = compose.zoom_plan(segs, read_json(W / "faces.json"), S["zoom"])
        compose.render(W / "master.mp4", tuple(m["size"]), segs, wav, tmp / "out.mp4", plan=plan, layers=layers, broll=br,
                       on_progress=lambda x: p.soft(progress=round(0.14 + 0.82 * x, 3)),
                       cancelled=lambda: self.stop or self.cancel.is_set(), max_mb=26 if LIGHT else 60)          # בשיחה אי אפשר להוריד קובץ של יותר מ-30
        chk = self.verify(tmp / "out.mp4", total, S["loudness"])
        if bed:
            try:
                chk["tune"] = music.inside(tmp / "out.mp4", *bed)
            except (ToolError, OSError, ValueError) as e:      # הבדיקה היא תוספת: הסרטון עצמו כבר תקין
                log("tune check:", e)
        (tmp / "cover.jpg").write_bytes(cov)
        out = self.deliver(p, tmp, d)
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            p.store_library()
        except OSError:                                    # הסרטון כבר מוכן: המדף הוא רק תוספת
            log_exc("library")
        p.set(status="done", stage="", progress=1, rendered_sig=rendered_sig, dress=dress, out=str(out), check=chk, rendered=time.time(), seen=False)
        log("rendered", p.name, "in %.0fs" % (time.time() - t0), level, chk)

    def cover_png(self, p, st, d):
        """תמונת השער כ-JPG."""
        import cv2
        c = d["cover"]
        photo = p.file_path(c["photo"]) if c.get("photo") else None
        if photo and photo.exists():
            im = compose.read_image(photo)
            pos = "50% 30%"
        else:
            im, pos = cover.frame(p.work / "master.mp4", c["t"]), "50% 0"
        png = st.cover(cover.jpeg(im, 95), [{k: w.get(k, 0) for k in ("t", "h", "g")} for w in c["words"]], d.get("side", "right"), pos)
        return cover.jpeg(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR), 93)

    @staticmethod
    def verify(path, want, loud):
        """בדיקה עצמית של הקובץ המוכן לפני שהוא נמסר."""
        i = media.probe(path)
        if (i["width"], i["height"]) != (1080, 1920) or not i["has_audio"] or abs(i["duration"] - want) > 0.25:
            raise ToolError("בדיקת הסרטון המוכן נכשלה: %sx%s, %.2f שניות במקום %.2f" % (i["width"], i["height"], i["duration"], want))
        a = audio.measure(path)
        return {"duration": round(i["duration"], 1), "mb": round(os.path.getsize(path) / 1e6, 1), "lufs": a["lufs"], "peak": a["peak"], "ok": abs(a["lufs"] - loud) < 1.2 and a["peak"] < 0}

    def deliver(self, p, tmp, d):
        """מעביר לתיקיית 'מוכן לפרסום'. קובץ טקסט שהמשתמש שינה בעצמו – לא נדרס."""
        name = safe_name(p.name)
        out = Path(p.state["out"]) if p.state.get("out") and Path(p.state["out"]).exists() else None
        old = p.state.get("video")
        if out and old and out.name != name and out.parent == OUT_DIR and not (OUT_DIR / name).exists():
            try:                                   # שם הסרטון השתנה: גם התיקייה שלו מקבלת את השם החדש
                out = out.rename(OUT_DIR / name)
                old = str(out / Path(old).name)
            except OSError:
                pass
        if out is None:
            out = OUT_DIR / name
            k = 2
            while out.exists() and any(out.iterdir()):
                out = OUT_DIR / ("%s (%d)" % (name, k))
                k += 1
        out.mkdir(parents=True, exist_ok=True)
        p.set(out=str(out))                        # אם המחשב ייכבה עכשיו, נמשיך לאותה תיקייה ולא ניצור שנייה

        def put(src, dst):
            for i in range(12):
                try:
                    os.replace(src, dst) if i == 0 and os.path.splitdrive(src)[0] == os.path.splitdrive(dst)[0] else shutil.move(str(src), str(dst))
                    return dst
                except PermissionError:
                    time.sleep(0.4)
            alt = dst.with_name("%s (חדש)%s" % (dst.stem, dst.suffix))      # הקובץ הישן פתוח בנגן
            shutil.move(str(src), str(alt))
            return alt
        with open(tmp / "out.mp4", "rb+") as f:            # הסרטון נכתב לדיסק עד הסוף, לפני שהוא נרשם כמוכן
            os.fsync(f.fileno())
        size = (tmp / "out.mp4").stat().st_size
        vid = put(tmp / "out.mp4", out / (name + ".mp4"))
        # שם הסרטון השתנה: הגרסה הקודמת שאנחנו יצרנו יורדת, כדי שלא יישארו שני סרטונים בתיקייה
        if old and Path(old) != vid and Path(old).parent == out and Path(old).exists() and Path(old).stat().st_size == p.state.get("video_size"):
            try:
                Path(old).unlink()
            except OSError:
                pass
        cov = put(tmp / "cover.jpg", out / "שער.jpg")
        body = texts.to_file(d["texts"], name)
        data = b"\xef\xbb\xbf" + body.encode("utf-8")
        mine, txt = set(p.state.get("txt_shas") or [p.state.get("txt_sha")]) | {hashlib.sha1(data).hexdigest()}, None
        for f in [out / ("תיאור והאשטגים%s.txt" % x) for x in ("", " (חדש)", " (חדש 2)")]:
            try:
                ours = not f.exists() or hashlib.sha1(f.read_bytes()).hexdigest() in mine
                if txt and ours:
                    f.unlink(missing_ok=True)              # גרסה קודמת שלנו: לא משאירים שני תיאורים
                elif ours:
                    f.write_bytes(data)
                    txt = f
            except OSError:                                # פתוח בתוכנה שנועלת אותו: הבא בתור
                continue
        p.set(txt_shas=sorted(x for x in mine if x), video=str(vid), video_size=size, cover_file=str(cov), txt_file=str(txt) if txt else None)
        return out

    # ---------- פעולות מהמסך ----------
    def approve(self, pid):
        p = project.get(pid)
        if not p or not p.has_doc():
            raise ToolError("הסרטון עוד לא מוכן")
        if not p.segs():
            raise ToolError("כל הכתוביות הוצאו – אין מה להציג")
        if not all((p.work / n).exists() for n in self.COPY + self.REMADE):      # סרטון ישן שקבצי העבודה שלו פונו
            p.set(approved=True, approved_at=p.state.get("approved_at") or time.time(), then="render")
            return self.wake(pid)
        with self.cv:
            first = not self.now and not self.q
        p.set(approved=True, approved_at=p.state.get("approved_at") or time.time(), status="rendering", stage=STAGES["render"] if first else "ממתין שהעבודה הקודמת תסתיים", progress=0.0, error="")
        self.put("render", pid)

    def retry(self, pid):
        p = project.get(pid)
        kind = "render" if p.state.get("failed") == "render" else "process"
        p.set(status="queued" if kind == "process" else "rendering", error="", progress=0)
        self.put(kind, pid)
