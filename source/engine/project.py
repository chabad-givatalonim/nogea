# -*- coding: utf-8 -*-
"""סרטון אחד במערכת: המצב שלו, המסמך שהמשתמש עורך, והיסטוריית השינויים.
המסמך נוצר פעם אחת. מרגע שנוצר – רק פעולות של המשתמש משנות כתוביות, וכל שינוי נשמר מיד."""
import copy
import hashlib
import json
import os
import shutil
import threading
import time
import uuid

import numpy as np

import builder
import compose
import cover
import cuts
import edits
import knowledge
import learn
import lexicon
import media
import moments
import music
import stage
import texts
from common import (FFMPEG, IMAGE_EXT, LIBRARY, LOW_PRIORITY, PROJECTS, VIDEO_EXT, ToolError, log, read_json, run, safe_name, settings, write_json)
from hebrew import norm

_reg, _reg_lock = {}, threading.RLock()


def get(pid):
    with _reg_lock:
        p = _reg.get(pid)
        if p is None and (PROJECTS / pid / "project.json").exists():
            p = _reg[pid] = Project(pid)
        return p


def all_projects():
    out = []
    for d in PROJECTS.iterdir() if PROJECTS.exists() else []:
        if d.is_dir():
            p = get(d.name)
            if p:
                out.append(p)
    return sorted(out, key=lambda p: p.state.get("created", 0), reverse=True)


def create(name, sources, sig, extra=()):
    pid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    d = PROJECTS / pid
    (d / "work").mkdir(parents=True)
    write_json(d / "project.json", {"id": pid, "name": safe_name(name), "created": time.time(), "sources": [str(s) for s in sources], "sig": sig,
                                   "extra": [str(e) for e in extra], "status": "queued", "stage": "", "progress": 0, "approved": False, "parsha": texts.find_parsha(name)})
    return get(pid)


def forget(pid):
    """מוחק את תיקיית העבודה של הסרטון. נקרא רק אחרי אישור מפורש של המשתמש."""
    with _reg_lock:
        _reg.pop(pid, None)
        shutil.rmtree(PROJECTS / pid, ignore_errors=True)


USERS = ("user", "num", "noai", "own", "focus", "len")          # סימנים של פעולה של המשתמש ברגע של תמונה


class Project:
    def __init__(self, pid):
        self.id = pid
        self.dir = PROJECTS / pid
        self.work = self.dir / "work"
        self.media = self.dir / "media"
        self.lock = threading.RLock()
        self.frame_lock = threading.Lock()
        self.state = read_json(self.dir / "project.json", {}) or {}
        self._doc = self._ana = self._env = self._pics = None
        self.pics_rev, self._unseen, self._csig, self._ids = 0, (None, []), (None, ""), {}
        self._tl, self.bed_err = (None, None), (None, "")
        self.undo_stack, self.redo_stack, self._last_op = [], [], (None, 0)

    # ---------- מצב ----------
    def set(self, **kw):
        with self.lock:
            self.state.update(kw)
            write_json(self.dir / "project.json", self.state, backup=True)

    def soft(self, **kw):
        """עדכון התקדמות בזיכרון בלבד (בלי כתיבה לדיסק בכל אחוז)."""
        self.state.update(kw)

    @property
    def name(self):
        return self.state.get("name", self.id)

    # ---------- מסמך ----------
    def has_doc(self):
        return self._doc is not None or (self.dir / "doc.json").exists() or (self.dir / "doc.json.bak").exists()

    def doc(self):
        with self.lock:
            if self._doc is None:
                self._doc = read_json(self.dir / "doc.json")
            return self._doc

    def untouched(self):
        """המשתמש עוד לא שינה כאן כלום: הכול כמו שהמערכת בנתה, והתמונות כולן שלה ועוד לא אושרו."""
        with self.lock:
            d, was, F = self.doc(), read_json(self.dir / "history" / "original.json"), self.files()
            if not was or d["touched"] or any(d.get(k) != was.get(k) for k in ("lines", "music", "side")) or any(d["cover"].get(k) != was["cover"].get(k) for k in ("t", "photo")):
                return False
            if any(not f.get("ai") or f.get("ok") == "user" for f in F.values()):
                return False
            return not any(m.get("src") in ("user", "plan") or any(m.get(k) for k in USERS)
                           or (m.get("file") and (F.get(m["file"]) or {}).get("kid") != m.get("kid")) for m in d["broll"])

    def improve(self, ana, doc):
        """אחרי שיפור של הכללים: המסמך שנבנה מחדש מחליף את הקודם, רק אם המשתמש עוד לא שינה בו כלום. הקודם נשמר בהיסטוריה.
        תמונה שהמערכת כבר הכינה או הזמינה ממשיכה, כל עוד מה שנאמר באותו רגע מצדיק אותה. True = משהו השתנה."""
        with self.lock:
            if not self.untouched():
                return False
            was, old_ana = self.doc(), self.analysis()
            same = doc["lines"] == was["lines"]
            if same:
                ana, doc = old_ana, copy.deepcopy(was)
            elif was.get("music"):
                doc["music"] = was["music"]
            try:
                self._ana, self._doc, self._tl = ana, doc, (None, None)
                old = {m["kid"]: m for m in was["broll"] if m.get("kid")}
                new = [dict(m, id=(old.get(m["kid"]) or {}).get("id") or "M" + uuid.uuid4().hex[:8], file=(old.get(m["kid"]) or {}).get("file"))
                       for m in moments.suggest(doc, self.segs(), self.state.get("parsha"))]
                new += [copy.deepcopy(m) for m in was["broll"] if m.get("file") and self._right(m) and all(m["kid"] != x["kid"] and (m["b"] <= x["a"] or m["a"] >= x["b"]) for x in new)]
                doc.update(rev=was["rev"], broll=new)
                self._auto(doc)

                def seen(d):
                    return [(m["a"], m["b"], m.get("kid"), m.get("file")) for m in d["broll"]], d["cover"]["words"], d["texts"]
                if same and seen(doc) == seen(was):
                    self._ana, self._doc, self._tl = old_ana, was, (None, None)
                    return False
                write_json(self.dir / "history" / "before-update.json", was)
                write_json(self.dir / "analysis.json", ana)
                self.undo_stack.clear()
                self.redo_stack.clear()
                self.save()
                write_json(self.dir / "history" / "original.json", doc)
            except Exception:
                self._ana, self._doc, self._tl = old_ana, was, (None, None)
                raise
            if (self.dir / "pictures.json").exists():
                self.save_pics()                       # הזמנות של רגעים שיצאו לא ממשיכות
            return True

    def init_doc(self, ana, doc):
        """נקרא פעם אחת. אם כבר יש מסמך – לא נוגעים בו."""
        with self.lock:
            if self.has_doc():
                return False
            write_json(self.dir / "analysis.json", ana)
            write_json(self.dir / "doc.json", doc)
            write_json(self.dir / "history" / "original.json", doc)
            self._ana, self._doc = ana, doc
            return True

    def analysis(self):
        if self._ana is None:
            self._ana = read_json(self.dir / "analysis.json")
        return self._ana

    def env(self):
        if self._env is None:
            self._env = np.load(self.work / "env.npy") if (self.work / "env.npy").exists() else np.zeros(1, np.float32)
        return self._env

    def save(self):
        with self.lock:
            self._doc["rev"] += 1
            self._tl = (None, None)
            write_json(self.dir / "doc.json", self._doc, backup=True)
            self._snapshot()

    def _snapshot(self):
        """גיבוי נוסף כל כמה דקות, כך שאפשר תמיד לחזור אחורה."""
        h = self.dir / "history"
        h.mkdir(exist_ok=True)
        f = h / (time.strftime("%Y%m%d-%H") + "%d.json" % (time.localtime().tm_min // 10))
        write_json(f, self._doc)
        old = sorted(p for p in h.glob("2*.json"))
        for p in old[:-40]:
            p.unlink(missing_ok=True)

    # ---------- ציר הזמן ----------
    def segs(self):
        d, a = self.doc(), self.analysis()
        key = json.dumps([[l["a"], l["b"], bool(l.get("cut"))] for l in d["lines"]])
        if self._tl[0] != key:
            self._tl = (key, cuts.edl(d["lines"], a["islands"], a["junk"], a["ends"], self.env(), a["frames"]))
        return self._tl[1]

    def sig(self):
        s = settings()
        return hashlib.sha1(json.dumps([self.segs(), s["zoom"], 4]).encode()).hexdigest()[:12]

    def content_sig(self):
        """טביעת אצבע של כל מה שמשפיע על התוצר. כך יודעים אם יש שינויים שעוד לא בסרטון המוכן."""
        with self.lock:
            d = self.doc()
            key = (d["rev"], self.pics_rev)
            if self._csig[0] == key:
                return self._csig[1]
            F = self.files()
            x = [[[l["id"], l["a"], l["b"], [[w["t"], int(bool(w.get("h")))] for w in l["words"]]] for l in d["lines"] if not l.get("cut")], d.get("side"),
                 [[w["t"], int(bool(w.get("h")))] for w in d["cover"]["words"]], d["cover"].get("t"), d["cover"].get("photo"),
                 [[m["a"], m["b"], m["file"], m.get("len"), m.get("focus")] for m in d["broll"] if self.sure(m, F)],
                 [d["texts"].get(k) for k in ("instagram", "tiktok", "youtube", "whatsapp")]]
            if d.get("music"):
                x.append([d["music"][k] for k in ("file", "start", "level")])
            self._csig = (key, hashlib.sha1(json.dumps(x, ensure_ascii=False).encode("utf-8")).hexdigest()[:16])
            return self._csig[1]

    @staticmethod
    def sure(m, F):
        """הקובץ של הרגע נכנס לסרטון הסופי: קובץ של המשתמש, או תמונה שהמערכת יצרה ומישהו כבר אישר. תמונה שאף אחד לא ראה לא יוצאת לפרסום."""
        f = F.get(m.get("file") or "")
        return bool(f) and (not f.get("ai") or bool(f.get("ok")))

    def timeline(self):
        with self.lock:
            d, segs = self.doc(), self.segs()
            total = cuts.total(segs)
            times = cuts.caption_times(d["lines"], segs)
            cap = {i: [a, b] for i, a, b in times}
            br = [{"id": m["id"], "s": s, "e": e} for m, s, e in moments.placed(d, segs, need_file=False)]
            return {"total": round(total, 3), "logos": cuts.logos_at(total, times), "anim": {k: v for k, v in (stage.anim_info() or {}).items() if k != "file"}, "cap": cap, "broll": br, "sig": self.sig(), "preview": self.preview_file(), "bed": self.bed(),
                    "raw": round(self.analysis()["frames"] / 30, 1)}

    def preview_file(self):
        f = self.work / ("edit-%s.mp4" % self.sig())
        return f.name if f.exists() else None

    def bed(self):
        """המנגינה של הסרטון לנגן התצוגה. file ריק = עוד נבנית."""
        with self.lock:
            m = self.doc().get("music")
            if not m or not self.segs():
                return None
            k = music.key(m, self.segs())
            f = self.work / ("bed-%s.wav" % k)
            return {"file": f.name if f.exists() else None, "gain": round(music.gain(m), 4), "err": self.bed_err[1] if self.bed_err[0] == k else ""}

    def lacks(self):
        """משהו מהתצוגה של הגרסה הנוכחית עוד לא נבנה."""
        b = self.bed()
        return not self.preview_file() or bool(b and not b["file"] and not b["err"])

    def frames(self, times, w):
        """פריימים מהסרטון כקבצי תמונה (לשער ולרשימה). נוצרים פעם אחת ונשמרים."""
        d = self.dir / "frames"
        d.mkdir(exist_ok=True)
        out = {t: d / ("%d-%d.jpg" % (int(round(t * 1000)), w)) for t in times}
        with self.frame_lock:
            for t, f in out.items():
                if f.exists():
                    continue
                if w > 540:
                    im = cover.frame(self.work / "master.mp4", t)
                else:
                    fr = media.sample_frames(self.work / "proxy.mp4", [t], w)
                    if not fr:
                        raise ToolError("אין פריים בזמן הזה")
                    im = fr[0][1]
                part = f.with_suffix(".part")
                part.write_bytes(cover.jpeg(im, 90))
                os.replace(part, f)
        return out

    # ---------- פעולות המשתמש ----------
    def _push_undo(self, op):
        key = (op["op"], op.get("id"))
        now = time.time()
        group = op["op"] == "text" and self._last_op[0] == key and now - self._last_op[1] < 2.5
        self._last_op = (key, now)
        if not group:
            self.undo_stack.append(copy.deepcopy(self._doc))
            del self.undo_stack[:-80]
        self.redo_stack.clear()

    def apply(self, op):
        """מבצע פעולה אחת, שומר, לומד. מחזיר מידע נוסף לתצוגה (למשל מיקום הסמן)."""
        with self.lock:
            d, kind, info = self.doc(), op["op"], {}
            if kind in ("undo", "redo"):
                a, b = (self.undo_stack, self.redo_stack) if kind == "undo" else (self.redo_stack, self.undo_stack)
                if not a:
                    return {"empty": True}
                b.append(copy.deepcopy(d))
                rev = d["rev"]
                self._doc = a.pop()
                self._doc["rev"] = rev
                self._last_op = (None, 0)
                self._after()
                return {"undone": True}
            before = copy.deepcopy(d) if kind != "text" else None
            if kind != "b_number":
                self._push_undo(op)
            try:
                info = self._do(d, kind, op) or {}
            except Exception:
                self.undo_stack.pop() if self.undo_stack and kind != "b_number" else None
                if before is not None:
                    self._doc = before
                raise
            self._after()
            return info

    def _after(self):
        d = self._doc
        d["lines"].sort(key=lambda l: (l["a"], l["b"]))
        for l in d["lines"]:
            g = builder.quick_glue(l["words"]) if any("g" not in w for w in l["words"]) else None
            for k, w in enumerate(l["words"]):
                if "g" not in w:
                    w["g"] = g[k]
        self._drop_jobs()
        self.save()
        try:
            self.learn()
        except Exception as e:  # noqa: BLE001 – למידה לעולם לא מפילה שמירה
            log("learn:", e)

    def learn(self):
        pairs, d = [], self.doc()
        ok = [w["t"] for l in d["lines"] for w in l["words"] if w.get("ok") and w.get("sus") and not lexicon.listed(w["t"])]
        raws = {norm(w["t"]): w["raw"] for l in d["lines"] for w in l["src"] if w.get("raw")}
        for wrong, right, left, after in edits.corrections(d):
            raw = raws.get(norm(wrong))
            if raw and norm(raw) == norm(right):
                learn.remove(raw)          # המערכת "תיקנה" לשווא והמשתמש החזיר – שוכחים את הכלל
                if not lexicon.listed(right):
                    ok.append(right)       # והמילה שלו קיימת, גם אם אינה באוצר המילים
                continue
            pairs.append((raw or wrong, right, left, after))
        learn.update_project(self.id, pairs, ok)

    def _do(self, d, kind, op):
        lid = op.get("id")
        if kind == "text":
            edits.set_text(d, lid, op["text"])
            self._auto(d)
        elif kind == "split":
            f = edits.split(d, lid, op["before"], op["after"], self.env(), op.get("nid"))
            self._auto(d)
            return {"focus": f, "at": 0}
        elif kind == "merge":
            r = edits.merge(d, lid)
            self._auto(d)
            if r:
                return {"focus": r[0], "word": r[1]}
        elif kind == "cut":
            edits.set_cut(d, lid, op["on"])
            self._auto(d)
        elif kind == "keep":
            next(l for l in d["lines"] if l["id"] == lid).pop("doubt", None)
        elif kind == "hl":
            edits.set_highlight(d, lid, int(op["k"]), op.get("on"))
        elif kind == "ok":
            edits.confirm_word(d, lid, int(op["k"]))
        elif kind == "side":
            d["side"] = "left" if op["side"] == "left" else "right"
        elif kind == "cover":
            c = d["cover"]
            if "text" in op:
                hl = {norm(w["t"]) for w in c["words"] if w.get("h")}
                ws = [{"t": t, "h": int(norm(t) in hl)} for t in edits.tokenise(op["text"])[:14]]
                g = builder.quick_glue(ws)
                c["words"] = [dict(w, g=g[k]) for k, w in enumerate(ws)]
                d["touched"]["cover"] = 1
            if "hl" in op:
                w = c["words"][int(op["hl"])]
                w["h"] = int(not w.get("h"))
                d["touched"]["cover"] = 1
            if "t" in op:
                c["t"] = float(op["t"])
                c.pop("photo", None)
            if "photo" in op:
                c["photo"] = op["photo"]
        elif kind == "texts":
            if op["key"] in ("instagram", "tiktok", "youtube", "whatsapp"):
                d["texts"][op["key"]] = str(op["value"])[:3000]
                d["touched"][op["key"]] = 1
        elif kind == "music":
            music.change(self, d, op)
        elif kind.startswith("b_"):
            return self._broll(d, kind[2:], op)
        else:
            raise ValueError("unknown op " + kind)

    def _auto(self, d):
        """השער, התיאור וההצעות לתמונות מתעדכנים עם תיקוני הכתוביות – כל עוד המשתמש לא שינה אותם בעצמו."""
        t = d["touched"]
        d["lines"].sort(key=lambda l: (l["a"], l["b"]))
        if not t.get("cover"):
            d["cover"]["words"] = texts.hook(d)
        fresh = texts.build(d, self.state.get("parsha"), seed=len(self.id))
        for k in ("instagram", "tiktok", "youtube", "whatsapp"):
            if not t.get(k):
                d["texts"][k] = fresh[k]
        if t.get("broll") or any(m.get("src") == "plan" for m in d["broll"]):
            return
        # רגע שהמשתמש מילא, ערך או הוסיף – נשאר כמו שהוא. השאר הן הצעות, והן נבחרות מחדש לפי הנוסח המתוקן.
        # רעיון שנעלם לרגע באמצע הקלדה וחזר הוא אותו רגע, והתמונה שכבר הוזמנה בשבילו ממשיכה
        keep = [m for m in d["broll"] if self._held(m)]
        self._ids.update({(m["a"], m.get("kid")): m["id"] for m in d["broll"]})
        old = self._ids
        used = {m.get("kid") for m in keep if m.get("kid")}
        for m in moments.suggest(d, self.segs(), self.state.get("parsha")):
            if m["kid"] not in used and all(m["b"] <= k["a"] or m["a"] >= k["b"] for k in keep):
                keep.append(dict(m, id=old.get((m["a"], m["kid"])) or "M" + uuid.uuid4().hex[:8]))
        d["broll"] = sorted(keep, key=lambda m: m["a"])

    @staticmethod
    def _held(m):
        """רגע שכבר יש בו משהו של המשתמש (קובץ, תיאור, מספר, החלטה), או תמונה שכבר מוכנה."""
        return bool(m.get("file") or m.get("user") or m.get("num") or m.get("noai") or m.get("src") == "user")

    # ---------- תמונות שהמערכת יוצרת ----------
    def pics(self):
        """מצב העבודה על התמונות. נשמר בנפרד מהמסמך: זה לא תוכן, רק מה כבר הוזמן ומה נבדק."""
        with self.lock:
            if self._pics is None:
                self._pics = read_json(self.dir / "pictures.json", {}) or {}
            self._pics.setdefault("jobs", {})
            return self._pics

    def save_pics(self):
        with self.lock:
            here = {m["id"] for m in self.doc()["broll"]}
            P = self.pics()
            P["jobs"] = {k: j for k, j in P["jobs"].items() if k in here or (j.get("rid") and time.time() - j.get("t", 0) < 1800)}
            self.pics_rev += 1
            write_json(self.dir / "pictures.json", P)

    def _drop_jobs(self):
        """המשתמש שם קובץ משלו: התמונה שהוזמנה לרגע הזה כבר לא נחוצה, וההזמנה שלה מתבטלת."""
        if self._pics is None and not (self.dir / "pictures.json").exists():
            return
        P, F, gone = self.pics(), self.files(), False
        for m in self._doc["broll"]:
            j, f = P["jobs"].get(m["id"]), F.get(m.get("file") or "")
            if j and f and not f.get("ai") and j.get("old") != m["file"]:
                gone = True
                del P["jobs"][m["id"]]
                if j.get("rid") and j["st"] == "asked":
                    P.setdefault("drop", []).append(j["rid"])
        if gone:
            self.save_pics()

    def _everywhere(self, change):
        """שינוי שהמערכת עשתה ולא המשתמש: נכנס גם לגרסאות של "ביטול פעולה", כדי שביטול יחזיר רק את מה שהמשתמש עשה."""
        did = change(self.doc())
        for s in self.undo_stack + self.redo_stack:
            change(s)
        if did:
            self.save()
        return did

    def place_ai(self, mid, fid, old=None):
        """תמונה שהמערכת הכינה נכנסת לרגע שלה, רק אם הוא עדיין ריק או עם התמונה הקודמת שלה. False = המשתמש כבר בחר אחרת."""
        def put(d):
            m = next((m for m in d["broll"] if m["id"] == mid), None)
            if m is None or m.get("noai") or m.get("file") not in (None, old):
                return False
            m["file"] = fid
            for k in ("focus", "own"):
                m.pop(k, None)
            return True
        with self.lock:
            f = self.files().get(old or "")
            if f and not f.get("ai"):              # במקום קובץ של המשתמש, לבקשתו: "ביטול פעולה" מחזיר את שלו
                was = copy.deepcopy(self.doc())
                if not put(self._doc):
                    return False
                self.undo_stack.append(was)
                del self.undo_stack[:-80]
                self.redo_stack.clear()
                self.save()
                return True
            return self._everywhere(put)

    def describe_ai(self, mid, scene, en, motion):
        """תיאור לרגע שהמשתמש הוסיף בלי לכתוב מה רואים בו."""
        def put(d):
            m = next((m for m in d["broll"] if m["id"] == mid), None)
            if m is None or m.get("scene"):
                return False
            m.update(scene=scene, en=en, motion=motion, prompt=moments.prompt_from(en, m.get("kid")))
            return True
        with self.lock:
            return self._everywhere(put)

    def redraw(self, mid, en=None, motion=None):
        """לפני שתמונה של המערכת מוכנת מחדש לפי כלל חדש. en = תיאור אנגלי מתוקן, לאותה סצנה. False = לא נוגעים: המשתמש אישר אותה, כתב את הרגע בעצמו, או שם שם משהו אחר."""
        def put(d):
            m = next((m for m in d["broll"] if m["id"] == mid), None)
            if m is None or not en:
                return False
            m.update(en=en, motion=motion or "", prompt=moments.prompt_from(en, m.get("kid")))
            return True
        with self.lock:
            m = next((m for m in self.doc()["broll"] if m["id"] == mid), None) or {}
            f = self.files().get(m.get("file") or "") or {}
            if not f.get("ai") or f.get("ok") == "user" or any(m.get(k) for k in ("user", "own", "noai")):
                return False
            self._everywhere(put)
            return True

    def reprompt(self):
        """ההנחיות שאפשר להעתיק למחולל תמונות, לפי הכללים וההגדרות של עכשיו."""
        def put(d):
            new = {m["id"]: moments.prompt_of(m) for m in d["broll"]}
            did = any(m.get("prompt") != new[m["id"]] for m in d["broll"])
            for m in d["broll"]:
                m["prompt"] = new[m["id"]]
            return did
        with self.lock:
            return self._everywhere(put)

    def retext(self):
        """ההאשטגים או השורה הקבועה השתנו: התיאורים שהמשתמש לא כתב בעצמו נכתבים מחדש."""
        def put(d):
            new = {k: v for k, v in texts.build(d, self.state.get("parsha"), seed=len(self.id)).items() if not d["touched"].get(k) and d["texts"].get(k) != v}
            d["texts"].update(new)
            return bool(new)
        with self.lock:
            return self._everywhere(put)

    def set_plan(self, rows):
        """רגעים שנבחרו מתוך קריאת כל הסרטון מחליפים את ההצעות מהמאגר. מה שהמשתמש נגע בו נשאר."""
        rows = [dict(r, id="M" + uuid.uuid4().hex[:8]) for r in rows]

        def put(d):
            keep = [m for m in d["broll"] if self._held(m) or m.get("real")]
            d["broll"] = sorted(keep + [copy.deepcopy(r) for r in rows if all(r["b"] <= k["a"] or r["a"] >= k["b"] for k in keep)], key=lambda m: m["a"])
            return True
        with self.lock:
            self._everywhere(put)
        return rows

    def first_ideas(self):
        """הצעות ראשונות לתמונות, מיד אחרי שהמסמך נוצר."""
        with self.lock:
            self._auto(self.doc())
            self.save()

    def _right(self, m):
        """מה שנאמר ברגע הזה מצדיק את המושג שלו, לפי הכללים של עכשיו."""
        said = [w["t"] for l in moments.live(self.doc()) if l["b"] > m["a"] and l["a"] < m["b"] for w in l["words"]]
        return m.get("kid") in {k[0] for k, _, _ in knowledge.find(said, self.state.get("parsha"))}

    def refresh(self):
        """אחרי עדכון של המערכת: הצעה שהכללים החדשים כבר לא מצדיקים יוצאת, והרגע נבחר מחדש. כך גם תמונה שהמערכת הכינה ואיש עוד לא אישר.
        מה שהמשתמש עשה או אישר, וכל תמונה שעדיין נכונה, לא משתנים."""
        with self.lock:
            d, F = self.doc(), self.files()

            def ours(m):
                f = F.get(m.get("file") or "") or {}
                return m.get("src") == "kb" and not any(m.get(k) for k in USERS) and (not m.get("file") or bool(f.get("ai")) and f.get("ok") != "user")
            wrong = [m["id"] for m in d["broll"] if ours(m) and not self._right(m)]
            if d["touched"].get("broll") or not wrong:
                return False
            d["broll"] = [m for m in d["broll"] if m["id"] not in wrong]
            self._auto(d)
            self.save()
            return True

    # ---------- תמונות ----------
    def _moment(self, d, mid):
        m = next((m for m in d["broll"] if m["id"] == mid), None)
        if m is None:
            raise KeyError("moment")
        return m

    def _broll(self, d, what, op):
        if what == "add":
            L = moments.live(d)
            i = next((k for k, l in enumerate(L) if l["id"] == op["line"]), None)
            if i is None:
                raise KeyError("line")
            j = next((k for k, l in enumerate(L) if l["id"] == op["to"]), i) if op.get("to") else None
            a, b, _ = moments.span(d, i) if j is None else (L[i]["a"], L[max(i, j)]["b"], j)          # to = בדיוק השורות האלה (עריכה מצ'אט)
            # לא נכנסים למשפט שכבר יש לו רגע משלו
            later = [x["a"] for x in d["broll"] if x["a"] > a + 0.3]
            b = min(b, max(min(later), L[i]["b"])) if later else b
            m = {"id": "M" + uuid.uuid4().hex[:8], "a": round(a, 3), "b": round(b, 3), "scene": str(op.get("scene", ""))[:400], "prompt": "", "kid": None,
                 "src": "user", "real": False, "file": op.get("file"), "user": 1}
            hit = moments.ideas_for([w["t"] for w in L[i]["words"]], (), self.state.get("parsha"))
            if not m["scene"] and hit:
                m.update({k: hit[0][1][k] for k in ("scene", "prompt", "kid", "real")})
            d["broll"].append(m)
            return {"moment": m["id"]}
        if what == "number":                       # התיאורים הועתקו עם מספרים: מכאן "תמונה 3" היא תמיד אותו רגע
            for mid, n in op["nums"].items():
                self._moment(d, mid)["num"] = int(n)
            return
        if what == "scene" and op.get("b") is not None and not any(m["id"] == op["id"] for m in d["broll"]):
            # בזמן שהמשתמש כתב, הרגעים נבחרו מחדש: התיאור שלו נכנס לרגע שעומד עכשיו על אותן מילים, או פותח אחד חדש
            m = next((m for m in d["broll"] if m["a"] < op["b"] - 0.02 and m["b"] > op["a"] + 0.02), None)
            if m is None:
                m = {"id": "M" + uuid.uuid4().hex[:8], "a": float(op["a"]), "b": float(op["b"]), "scene": "", "prompt": "", "kid": None, "src": "user", "real": False, "file": None, "user": 1}
                d["broll"].append(m)
            op["id"] = m["id"]
        m = self._moment(d, op["id"])
        if what == "del":
            d["broll"].remove(m)
            d["touched"]["broll"] = 1
        elif what == "clear":
            m["file"] = None
            m.pop("own", None)
            m["noai"] = 1                          # המשתמש רוצה כאן את הפנים שלו: לא ממלאים שוב לבד
        elif what == "file":
            m["file"] = op["file"]
            m["own"] = 1                           # המשתמש בחר את הקובץ הזה: תמונה של המערכת לא דוחקת אותו
            for k in ("off", "focus", "noai"):
                m.pop(k, None)
        elif what == "swap":
            o = self._moment(d, op["with"])
            for k in ("file", "focus", "noai", "own"):
                m[k], o[k] = o.get(k), m.get(k)
        elif what == "scene":
            m["scene"] = str(op["text"]).strip()[:400]
            k = knowledge.BY_ID.get(m.get("kid"))
            if m["scene"] and not (k and m["scene"] == k[3]):      # כללי הדיוק והמדף הולכים לפי מה שכתוב עכשיו, ולא לפי ההצעה שהייתה כאן
                found = [x[0] for x, _, _ in knowledge.find(m["scene"].split(), self.state.get("parsha"))]
                if m.get("kid") not in found:
                    m["kid"] = found[0] if found else None
                    m["real"] = m["kid"] == "rebbe"
            m["prompt"] = "" if m.get("real") else moments.prompt_from(m["scene"], m.get("kid"))
            m["user"] = 1
            for k in ("en", "motion"):
                m.pop(k, None)
        elif what == "focus":
            m["focus"] = [min(1, max(0, float(op["x"]))), min(1, max(0, float(op["y"])))]
        elif what == "len":
            m["len"] = min(8.0, max(1.0, float(op["value"])))
            m["user"] = 1
        elif what == "move":
            L = moments.live(d)
            i = next(k for k, l in enumerate(L) if l["id"] == op["line"])
            a, b, _ = moments.span(d, i)
            m.update(a=round(a, 3), b=round(b, 3), user=1)

    # ---------- קבצים שהמשתמש נתן ----------
    def files(self):
        return read_json(self.media / "files.json", {}) or {}

    def mark_file(self, fid, **kw):
        with self.lock:
            f = self.files()
            if fid in f:
                f[fid].update(kw)
                write_json(self.media / "files.json", f, backup=True)
                self.pics_rev += 1

    def unseen(self):
        """תמונות שהמערכת יצרה, משובצות בסרטון, ועוד אף אחד לא אישר."""
        with self.lock:
            key = (self.doc()["rev"], self.pics_rev)
            if self._unseen[0] != key:
                F = self.files()
                self._unseen = (key, [m["id"] for m, _, _ in moments.placed(self.doc(), self.segs()) if (F.get(m["file"]) or {}).get("ai") and not F[m["file"]].get("ok")])
            return self._unseen[1]

    def add_file(self, path, name, **more):
        """קולט תמונה או סרטון: בודק שנפתח, שומר עותק ויוצר תצוגה לדפדפן."""
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        fid = uuid.uuid4().hex[:10]
        self.media.mkdir(exist_ok=True)
        if ext not in VIDEO_EXT | IMAGE_EXT:
            raise ToolError("הקובץ %s הוא לא תמונה ולא סרטון" % name)
        dst = self.media / (fid + ext)
        shutil.copyfile(path, dst)
        rec = dict(more, id=fid, name=name, file=dst.name, added=time.time())
        try:
            if ext in VIDEO_EXT:
                info = media.probe(dst)
                if not info["has_video"]:
                    raise ToolError("אין תמונה בקובץ")
                rec.update(kind="video", w=info["width"], h=info["height"], dur=round(info["duration"], 2), view=fid + ".view.mp4", thumb=fid + ".jpg")
                clip = compose.VideoClip({"file": dst, "start": 0, "end": min(8.0, max(0.5, info["duration"] - 0.05))}, (540, 960))
                clip.close()
                run([FFMPEG, "-y", "-v", "error", "-i", dst, "-t", "9", "-an", "-vf", "scale=540:960:force_original_aspect_ratio=increase:force_divisible_by=2:in_color_matrix=%s,fps=30,format=yuv420p" % media._matrix(info),
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-movflags", "+faststart", self.media / rec["view"]], priority=LOW_PRIORITY)
                run([FFMPEG, "-y", "-v", "error", "-ss", "%.2f" % min(1.0, info["duration"] / 3), "-i", self.media / rec["view"], "-frames:v", "1", "-q:v", "4", self.media / rec["thumb"]])
            else:
                import cv2
                im = compose.read_image(dst)
                h, w = im.shape[:2]
                rec.update(kind="image", w=w, h=h, view=fid + ".view.jpg", thumb=fid + ".jpg")
                k = min(1.0, 1920 / max(h, w))
                cv2.imencode(".jpg", cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im, [1, 86])[1].tofile(str(self.media / rec["view"]))
                k = min(1.0, 480 / max(h, w))
                cv2.imencode(".jpg", cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im, [1, 84])[1].tofile(str(self.media / rec["thumb"]))
        except ToolError as e:
            dst.unlink(missing_ok=True)
            raise ToolError("לא הצלחתי לפתוח את הקובץ %s" % name) from e
        with self.lock:
            f = self.files()
            f[fid] = rec
            write_json(self.media / "files.json", f, backup=True)
        return rec

    def assign_files(self, fids):
        """משבץ כמה קבצים יחד: לפי מספר בשם, לפי מילים בשם, או לפי הסדר."""
        with self.lock:
            d, F = self.doc(), self.files()
            items = sorted(d["broll"], key=lambda m: m["a"])
            L = moments.live(d)

            def line_text(m):
                return " ".join(w["t"] for l in L for w in l["words"] if l["a"] < m["b"] and l["b"] > m["a"])
            res = moments.assign(items, [(f, F[f]["name"], F[f]["added"]) for f in fids if f in F], line_text,
                                 lambda m: m.get("file") and not ((F.get(m["file"]) or {}).get("ai") and F[m["file"]].get("ok") != "user"))
            if res:
                self._push_undo({"op": "b_file"})
                for f, i in res.items():
                    items[i].update(file=f, own=1)
                    for k in ("focus", "noai"):
                        items[i].pop(k, None)
                self._after()
            return {"placed": {f: items[i]["id"] for f, i in res.items()}, "left": [f for f in fids if f not in res]}

    def file_path(self, fid):
        r = self.files().get(fid)
        return self.media / r["file"] if r else None

    # ---------- ספריית קבצים מסרטונים קודמים ----------
    def library_for(self, m):
        if not m.get("kid"):
            return []
        lib = read_json(LIBRARY / "library.json", {}) or {}
        return [r for r in lib.get(m["kid"], []) if (LIBRARY / r["file"]).exists()]

    def shelf(self, m):
        """מה שמתאים לרגע הזה גם בלי לשאול: אותו תיאור, או שגם שם וגם כאן התיאור הוא של המערכת. קודם מה שלא הופיע הכי הרבה זמן."""
        return sorted((r for r in self.library_for(m) if r.get("scene") == m.get("scene") or (r.get("plain") and not m.get("user"))), key=lambda r: r.get("used", 0))

    def from_library(self, r):
        """עותק מהמדף לסרטון הזה. קובץ של המשתמש נשאר קובץ של המשתמש, ולכן לא נשלח לשום שירות."""
        return self.add_file(LIBRARY / r["file"], r["name"], lib=r["file"], **({"ai": 1, "ok": "user"} if r.get("ai") else {}))

    def use_library(self, mid, fname):
        r = next((r for v in (read_json(LIBRARY / "library.json", {}) or {}).values() for r in v if r["file"] == fname), None)
        if not r:
            raise KeyError("library")
        rec = self.from_library(r)
        self.apply({"op": "b_file", "id": mid, "file": rec["id"]})
        return rec

    def store_library(self):
        """אחרי אישור: קבצים ששובצו למושג מוכר נשמרים לשימוש חוזר."""
        with _reg_lock:
            lib = read_json(LIBRARY / "library.json", {}) or {}
            F, changed = self.files(), False
            for m in self.doc()["broll"]:
                r = F.get(m.get("file") or "")
                if not r or not m.get("kid") or m.get("off") or not self.sure(m, F):
                    continue
                src = self.media / r["file"]
                sig = "%s|%d" % (r["name"], src.stat().st_size if src.exists() else 0)
                rows = lib.setdefault(m["kid"], [])
                was = next((x for x in rows if x["file"] == r.get("lib") or x["sig"] == sig), None)
                if was:                            # כבר על המדף: זוכרים מתי השתמשנו, כדי לא לחזור על אותה תמונה שבוע אחרי שבוע
                    was["used"], changed = time.time(), True
                elif src.exists():
                    fn = "%s-%s" % (m["kid"], r["file"])
                    shutil.copyfile(src, LIBRARY / fn)
                    if (self.media / r["thumb"]).exists():
                        shutil.copyfile(self.media / r["thumb"], LIBRARY / (fn + ".jpg"))
                    rows.insert(0, {"file": fn, "name": r["name"], "kind": r["kind"], "sig": sig, "from": self.name, "used": time.time(),
                                    "ai": int(bool(r.get("ai"))), "scene": m.get("scene") or "", "plain": int(not m.get("user"))})
                    for x in rows[8:]:
                        for f in (LIBRARY / x["file"], LIBRARY / (x["file"] + ".jpg")):
                            f.unlink(missing_ok=True)
                    del rows[8:]
                    changed = True
            if changed:
                write_json(LIBRARY / "library.json", lib, backup=True)
