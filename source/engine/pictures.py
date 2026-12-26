# -*- coding: utf-8 -*-
"""יוצר התמונות: לכל רגע שנבחר בסרטון מכין לבד תמונה, בודק אותה, משבץ, ואת הרגעים הראשונים הופך לקטע וידאו קצר.
הכול ברקע ובחינם. אין אינטרנט, השירות עמוס, או שהתמונה לא יצאה טובה – הסרטון ממשיך כרגיל והרגע נשאר על הדובר.
תמונה שאף אחד לא בדק (לא המערכת ולא המשתמש) לעולם לא נכנסת לסרטון שיוצא לבד."""
import copy
import ctypes
import os
import random
import re
import threading
import time

import numpy as np

import compose
import knowledge
import moments
import net
import people
import project
import scenes
import services
from common import DATA, FFMPEG, FPS, H, LOW_PRIORITY, W, ToolError, cv2, log, log_exc, run, settings
from services import Stop

TRIES, CLIP_TRIES = 4, 2

LOOK = "Photorealistic cinematic film still, vertical composition, natural light, shallow depth of field, fine detail, rich natural colours, one single clear subject placed in the upper half of the frame with calm simple space below it"      # למטה עוברות הכתוביות
# דברים שהמראה שלהם נקבע בהלכה או במסורת: כלי יצירה טועים בהם, ולכן תמיד צריך עין של אדם
PRECISE = set("temple destruction tabernacle menorah ark tablets altar kohen incense laver halfshekel priestly heifer tefillin mezuzah torah camp sinai bikkurim species chanukah shofar kotel".split())
BAN = re.compile(r"\b(cross|crosses|crucifix|church\w*|cathedral|monks?|nuns?|halos?|angels?|idols?|statues?|gods?|goddess\w*|jesus|christ\w*|mosque|minaret\w*|sphinx|anubis|horus|hieroglyph\w*|"
                 r"logos?|captions?|subtitles?|rebbe|lubavitch\w*|schneerson|chabad|naked|nude|bikini|swimsuit|kiss\w*)\b", re.I)


# ---------- מה מציירים ----------
def drop_negatives(text):
    """מודל שמצייר נוטה לצייר גם את מה שכתוב "בלי". לכן בתיאור נשאר רק מה שכן רואים, ומה שאסור נבדק אחר כך."""
    kept = []
    for p in re.split(r"(?<=[.;,])\s+", text.strip()):
        m = re.search(r"\s*\b((but|and|that|which|who|while|with|yet)\s+)?((is|are|was|were|do|does|did|has|have|can)\s+)?(no|not|without|never|nor|none)\b", p, re.I)
        if m:                                   # "שיח בוער שאינו נשרף": נשאר השיח הבוער
            p = p[: m.start()] + (p[-1] if p[-1] in ".;," else "") if len(p[: m.start()].split()) >= 3 else ""
        if p:
            kept.append(p)
    return " ".join(kept).strip(" ,;") or text


def describe(m):
    """התיאור באנגלית של מה שרואים ברגע הזה. מי האנשים ומה על הראש שלהם: people.py"""
    if m.get("en"):
        return people.dress(m["en"])
    he, k, s = m.get("scene") or "", knowledge.BY_ID.get(m.get("kid")), scenes.BY_ID.get(m.get("kid"))
    ours = bool(k or s) and he == (k[3] if k else s[2])
    said, t = "" if ours else he, ((k[4] if k else s[3]) if ours else services.english(he)).rstrip(". ")          # said = המשתמש ניסח בעצמו
    if k:                                      # המראה המדויק של המושג נכנס גם לתיאור שהמשתמש ניסח בעצמו
        more = [p.strip() for p in k[5].split(",") if p.strip() and not re.search(r"\b(no|not|without|never|nor|real)\b", p, re.I)]
        return people.dress(". ".join([t] + more), said)
    return people.dress(t + (", present-day Israel, modest everyday clothing" if people.plain(t) else ", present-day Israel" if ours else ""), said)


def prompt(en):
    return "%s. %s." % (people.dress(drop_negatives(en)).rstrip(". "), LOOK)


def movement(m, en):
    """הנחיה להנעת התמונה: תנועה אחת קטנה וטבעית."""
    own = m.get("motion")
    return "%s %s. The camera moves in slowly and steadily, natural physics, realistic, calm." % (drop_negatives(en).rstrip(". ") + ".", (own or "Gentle natural movement: light, air, water and cloth move softly, people make one small calm gesture").rstrip(". "))


# ---------- הבחירה: אילו רגעים, מתוך כל הסרטון ----------
SYSTEM = """You are the picture editor of a short vertical Hebrew video. A rabbi speaks to the camera, and for a few moments the viewer sees a picture instead of the speaker. You choose those moments and describe each picture for an image generator.

You get the numbered caption lines in Hebrew with the length of each one in seconds. Lines marked (face) must stay on the speaker. Some lines come with a note that gives the accurate look of a Torah item.

How to choose:
- The picture must show exactly what is being said at that moment: the concrete thing that is named, or one small everyday scene which makes that very idea visible at once. Never decoration, never a vague symbol, never something that needs an explanation.
- Prefer lines with a concrete object, place, action or a strong image. Leave the speaker on screen for personal, direct sentences.
- Spread the moments over the video. A picture covers one line, or two or three lines which are one sentence.
- When two neighbouring lines contrast two things, both may get a picture.

How to describe:
- One clear subject that is understood within a second on a phone. It sits in the upper half of the frame, because captions cover the lower third.
- 25 to 50 English words: subject, action, place, light, camera distance. Only what is visible. Never mention what should be absent. No written words, screens with text or signs in the scene.
- People: ordinary present-day Israelis of the general public, of all ages and backgrounds, in modest everyday clothes, one or two at most, shown from behind, from the side or only their hands whenever that works. The video is for everyone and gently brings people closer, so viewers should see someone like themselves. No Haredi or Hasidic look (black suit, black hat, long beard, sidelocks) unless the words speak of a chassid, a rabbi or another specific figure. Never a real or recognisable person, never the Rebbe, never God.
{heads}
- Biblical scenes: the right land, period and simple clothing. Never statues, idols, animal-headed figures, halos, wings, crosses or churches.
- When a line has a note, follow the note exactly and return its name in "note".

Answer with JSON only, a list:
[{"from": 6, "to": 7, "he": "מה רואים, משפט קצר בעברית", "prompt": "English description", "motion": "one small natural movement in this scene, 6 to 15 words", "strength": 1 to 5, "note": "name or empty"}]"""
HEADS = ("- A man at prayer or at study wears a kippah.",
         "- Every man and every boy wears some head covering, and the description names it right beside the person, fitting the scene, the weather and the period: a small knitted kippah, a flat cap, a baseball cap, a sun hat, "
         "a wool hat, a hood, a helmet, a tarboosh; in Biblical scenes a cloth turban or a head wrap. This rule is only for Jews: non-Jewish figures (Pharaoh, Egyptians, Romans and others) are dressed as fits the person, the place and the period.")


def system():
    return SYSTEM.replace("{heads}", HEADS[people.on()])


def ask_plan(p, d, segs):
    """שולח את משפטי הסרטון לחשבון של המשתמש, ומקבל רגעים ותיאורים. מחזיר שורות ל-moments.from_plan. d, segs = המסמך כפי שהוא ברגע השאלה."""
    L, free = moments.live(d), moments.free_lines(d, segs)
    notes, text = {}, []
    for i, l in enumerate(L):
        ws = [w["t"] for w in l["words"]]
        text.append("%d (%.1fs)%s %s" % (i + 1, l["b"] - l["a"], "" if i in free else " (face)", " ".join(ws)))
        for k, _, _ in knowledge.find(ws, p.state.get("parsha"))[:2]:
            if i in free and k[0] != "rebbe":
                notes[k[0]] = "note %s (line %d): %s. %s" % (k[0], i + 1, people.dress(k[4]).rstrip("."), k[5])
    n = moments.how_many(sum(b - a for a, b in segs) / FPS)
    ask = "%sChoose %d moments (give up to %d, the best ones with the highest strength).\n\n%s%s" % (
        "Weekly Torah portion: %s\n" % p.state["parsha"] if p.state.get("parsha") else "", n, n + 2, "\n".join(text), "\n\n" + "\n".join(notes.values()) if notes else "")
    rows = services.find_json(services.think(system(), ask))
    rows = rows.get("moments") or rows.get("items") or [rows] if isinstance(rows, dict) else rows
    out = []
    for r in rows if isinstance(rows, list) else []:
        try:
            en, he, kid = drop_negatives(str(r["prompt"])), str(r["he"]).strip(), str(r.get("note") or "").strip()
            kid = kid if kid in notes else None
            if not re.search("[א-ת]", he) or re.search("[א-ת]", en) or len(en) < 15 or (BAN.search(en) and not kid):
                continue
            out.append({"from": int(r["from"]) - 1, "to": int(r.get("to") or r["from"]) - 1, "scene": he, "en": en, "motion": drop_negatives(str(r.get("motion") or "")), "kid": kid, "score": float(r.get("strength") or 3)})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def ask_scene(p, m):
    """רגע שהמשתמש הוסיף בלי תיאור: מה כדאי לראות בו."""
    L = moments.live(p.doc())
    said = " ".join(w["t"] for l in L if l["a"] < m["b"] - 0.02 and l["b"] > m["a"] + 0.02 for w in l["words"])
    around = " ".join(w["t"] for l in L for w in l["words"])
    r = services.find_json(services.think(system(), "Describe one picture for this sentence only: \"%s\"\nThe whole video, for context: %s\nAnswer with a JSON list that holds one item." % (said, around[:1500]), most=700))
    r = r[0] if isinstance(r, list) and r else r
    if not isinstance(r, dict) or not r.get("prompt") or BAN.search(drop_negatives(str(r["prompt"]))):
        raise Stop("bad", "no scene")
    return str(r.get("he") or "")[:400], drop_negatives(str(r["prompt"])), drop_negatives(str(r.get("motion") or ""))


# ---------- הבדיקה ----------
# (שאלה, מאיזו הסתברות פוסלים, מה אומרים למשתמש)
FLAWS = {
    "animal": ("Does any person in the picture have an animal feature, such as animal ears, an animal head, a snout, horns, a tail or fur on the body?", 0.35, "דמות משונה"),
    "body": ("Is a human or animal body in the picture clearly deformed, for example missing or extra fingers, an extra arm or leg, a melted hand or a distorted face?", 0.5, "גוף או יד לא טבעיים"),
    "broken": ("Is there an object in the picture that is clearly spoiled by a generation mistake: melted, fused with another object, duplicated, or floating in the air for no reason?", 0.55, "משהו לא טבעי בתמונה"),
    "text": ("Is there readable writing, a number, a logo, a watermark or a signature in the picture?", 0.5, "כיתוב בתמונה"),
    "idol": ("Is there a statue, an idol, or a carved or painted figure of a person, an animal or a god in the picture?", 0.35, "פסל או צורה"),
    "church": ("Is there a cross, a church, a monk or nun, a halo, a winged angel or any other Christian sign in the picture?", 0.35, "סימן לא יהודי"),
    "modest": ("Does the picture show a person in revealing clothes, or with bare shoulders, chest, belly or thighs?", 0.35, "לבוש לא צנוע"),
    "fake": ("Does the picture look like a drawing, a cartoon or an obvious computer graphic rather than a real photograph?", 0.6, "לא נראית אמיתית"),
    "grim": ("Is the picture disgusting, frightening or violent, for example a wound, a corpse or blood on a body?", 0.45, "תמונה קשה"),
}
BARE = {"bare": ("Is there a man or a boy (not a baby) in the picture whose head is visible and bare, with no kippah, hat, cap, turban, headcloth, hood, helmet or prayer shawl on it?", 0.5, "גבר בלי כיסוי ראש")}
CRITIC = """You check a generated picture (or frames of one generated clip) before it appears in a video by a rabbi for the general Jewish public. Look slowly at every person, hand, face, animal, building and background detail.
Report only problems which an attentive viewer would notice within three seconds: a person with animal parts, a deformed hand, limb or face, impossible or melted objects, writing or a logo, a statue or idol, a cross, church, halo or wings, immodest clothing, {heads}a wrong period or place, or a picture which does not show the requested scene.
Answer with JSON only: {"shows": "what is really visible, one sentence", "fits": true or false, "problems": ["..."]}"""


def judge(images, en, rule="", clip=False):
    """(עבר, מה לא טוב). שני בודקים שונים: שאלות ממוקדות, ומבט כללי. מספיק שאחד מהם פוסל."""
    hats = people.check(en)
    flaws = {**FLAWS, **(BARE if hats == "all" else {})}
    ask = {k: v[0] for k, v in flaws.items()}
    ask["match"] = "Does the picture clearly show this scene: %s?" % en[:600].rstrip(".")
    if rule:
        ask["rule"] = "Does anything visible in the picture break this rule: %s?" % rule[:300]
    if clip:
        ask["jump"] = "These are frames of one short clip in order. Does something appear, vanish, change shape or bend in an unnatural way between them?"
    a = services.look(images, ask, "Frames of one short clip" if clip else "")
    why = [v[2] for k, v in flaws.items() if a[k] >= v[1]]
    if a["match"] < 0.5:
        why.append("לא מראה את מה שנאמר")
    if a.get("rule", 0) >= 0.5:
        why.append("לא מדויק")
    if a.get("jump", 0) >= 0.6:
        why.append("תנועה לא טבעית")
    if why:
        return False, why
    heads = {"all": "a man or a boy with a bare head, ", "ours": "a Jewish man or boy with a bare head (the non-Jewish figures of the scene, such as Egyptians or Romans, may be bareheaded), ", "": ""}[hats]
    r = services.find_json(services.think(CRITIC.replace("{heads}", heads), "Requested scene: %s%s" % (en[:900], "\nRule: " + rule if rule else ""), images, 400))
    if isinstance(r, dict) and (r.get("fits") is False or r.get("problems")):
        return False, [str(x)[:120] for x in (r.get("problems") or ["לא מראה את מה שנאמר"])][:3]
    return True, []


def whole(b):
    """בדיקה בסיסית במחשב עצמו: הקובץ נפתח, בגודל סביר, ולא משטח אחיד."""
    im = cv2.imdecode(np.frombuffer(b, np.uint8), 1)
    if im is None or min(im.shape[:2]) < 500 or im.shape[0] < im.shape[1] * 1.3:
        return None
    small = cv2.resize(im, (90, 160), interpolation=cv2.INTER_AREA)
    return im if small.std() > 9 else None


def jpg(im, w=720, h=1280, q=90):
    """חיתוך אנכי מהמרכז, מוקטן, כ-JPG."""
    k = max(w / im.shape[1], h / im.shape[0])
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y, x = (im.shape[0] - h) // 2, (im.shape[1] - w) // 2
    return cv2.imencode(".jpg", im[y: y + h, x: x + w], [1, q])[1].tobytes()


def polish(src, dst):
    """הקטע מגיע קטן וב-16 תמונות בשנייה: מחליקים את התנועה ל-30, מגדילים בעדינות ומחדדים מעט."""
    import media
    i = media.probe(src)
    if not i["has_video"] or i["duration"] < 1.5 or i["height"] < i["width"]:
        raise Stop("bad", "clip %sx%s %.1fs" % (i["width"], i["height"], i["duration"]))
    f = [] if i["fps"] >= 28 else ["minterpolate=fps=%d:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1" % FPS]
    f += ["fps=%d" % FPS, "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos" % (W, H), "crop=%d:%d" % (W, H), "unsharp=5:5:0.55:5:5:0", "format=yuv420p"]
    run([FFMPEG, "-y", "-v", "error", "-i", src, "-an", "-vf", ",".join(f), "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-movflags", "+faststart", dst], timeout=400, priority=LOW_PRIORITY)


def frames_of(path, at=(0.1, 0.4, 0.7, 0.95)):
    if not hasattr(cv2, "VideoCapture"):
        import media
        d = media.probe(path)["duration"]
        return [im for _, im in media.sample_frames(path, [round(d * x, 3) for x in at], 540)]
    cap = cv2.VideoCapture(str(path))
    n, out = int(cap.get(7)), []
    for x in at:
        cap.set(1, min(n - 1, int(n * x)))
        ok, im = cap.read()
        if ok:
            out.append(im)
    cap.release()
    return out


# ---------- העובד ----------
def seed():
    return random.randrange(1, 2 ** 31)


def plugged():
    """מחובר לחשמל? על סוללה לא מחזיקים את המחשב ער רק בשביל תמונות."""
    s = (ctypes.c_ubyte * 12)()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))) and s[0] == 1


class Maker:
    def __init__(self, engine):
        self.engine, self.ev, self.work = engine, threading.Event(), threading.Lock()
        self.dark = 0.0                    # עד מתי לא לנסות: אין אינטרנט, או תקלה
        self.lost = False                  # אין אינטרנט

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def wake(self):
        self.dark = 0.0
        self.ev.set()

    # ---------- מי ומה ----------
    @staticmethod
    def cloud():
        return bool(services.key()) and not services.resting("cloud")

    def painter(self):
        """החשבון מצייר עכשיו. כשרק המצייר שלו לא עונה, התמונות באות מהמתנדבים והחשבון ממשיך לבחור ולבדוק."""
        return self.cloud() and not services.resting("painter")

    def offline(self):
        return self.lost and self.dark > time.time()

    @staticmethod
    def covers(p):
        """אילו תמונות המערכת באמת תכין לסרטון הזה: "all" (הסרטון בבדיקה), "user" (רק מה שהמשתמש ביקש), או כלום."""
        s = p.state
        if s.get("hidden") or s.get("asleep") or not s.get("ideas") or not p.has_doc():
            return None
        if s.get("status") == "review" and time.time() - max(s.get("created") or 0, s.get("woken") or 0) < 21 * 86400:
            return "all"
        return "user" if s.get("status") in ("review", "done", "error") else None

    @classmethod
    def wanted(cls, p, every=False):
        """הרגעים שהמערכת אחראית להם כרגע, לפי סדר הסרטון: [(רגע, עבודה)]. every = כולם, בכל מצב של הסרטון (עריכה מצ'אט, או סרטון שיוצא לבד)."""
        how = "all" if every else cls.covers(p)
        if not how:
            return []
        with p.lock:
            P, F, out = p.pics(), p.files(), []
            for m, _, _ in moments.placed(p.doc(), p.segs(), need_file=False):
                j, f = P["jobs"].get(m["id"]), F.get(m.get("file") or "")
                if m.get("noai") or m.get("real") or (m.get("file") and not (f and f.get("ai")) and not (j and j.get("old") == m["file"])):
                    continue               # החלטה או קובץ של המשתמש (אלא אם ביקש להחליף אותו), או רגע שצריך צילום אמיתי (הרבי)
                if how == "user" and not (j and j.get("user")):
                    continue
                if j is None:
                    if m.get("file"):
                        continue
                    j = P["jobs"][m["id"]] = {"st": "wait", "n": 0, "seed": seed()}
                if j["st"] in ("wait", "asked", "clip"):
                    out.append((m, j))
            return out

    def _projects(self):
        return [p for p in project.all_projects() if self.covers(p) == "all" or (self.covers(p) and any(j.get("user") for j in p.pics()["jobs"].values()))]

    def busy(self):
        """יש תמונה שבדרך: המערכת נשארת ברקע גם אם החלון נסגר, אבל לא לנצח."""
        if not settings()["pics"] or self.dark > time.time():
            return False
        for p in self._projects():
            for _, j in self.wanted(p):
                if j["st"] in ("wait", "asked") and time.time() - j.setdefault("born", time.time()) < 4500 and j.get("next", 0) - time.time() < 1500:
                    return True
        return False

    def _loop(self):
        awake = False
        while not self.engine.stop:
            did = False
            try:
                if settings()["pics"] and time.time() >= self.dark:
                    for p in self._projects():
                        with self.work:
                            did = self.step(p) or did
                    self.lost = False
            except net.Offline as e:
                self.dark, self.lost = time.time() + 45, True
                log("pictures: offline", e)
            except Exception:  # noqa: BLE001 – תמונה היא תוספת, ולעולם לא מפילה את המערכת
                self.dark, self.lost = time.time() + 60, False
                log_exc("pictures")
            want = self.busy() and plugged()
            if want != awake:              # מחשב שנרדם באמצע ההמתנה מאבד את המקום בתור
                awake = want
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if want else 0))
            self.ev.wait(0.2 if did else 5)
            self.ev.clear()

    # ---------- צעד אחד ----------
    def step(self, p, auto=False, only=None):
        """עבודה אחת לסרטון הזה. True = משהו התקדם, ואפשר להמשיך מיד. only = רק תמונות או רק קטעים (בעריכה מצ'אט, שם הרגעים נבחרים בשיחה)."""
        for rid in p.pics().pop("drop", []):                   # הזמנות של רגעים שהמשתמש כבר מילא בעצמו
            threading.Thread(target=services.crowd_drop, args=(rid,), daemon=True).start()
        if not only and self.cloud() and (auto or self.covers(p) == "all") and self.plan(p):
            return True
        mine, had, lost, did = self.wanted(p, every=auto or bool(only)), self.painter(), [], False
        for stage in [s for s in (self.still, self.clip) if only in (None, s.__name__)]:
            for m, j in mine:
                if j.get("next", 0) > time.time() or (stage == self.clip) != (j["st"] == "clip"):
                    continue
                try:
                    did = stage(p, m, j, auto)
                except Stop as e:
                    did = self.stopped(p, j, e, had)
                except net.Offline as e:
                    lost.append((j, e))
                if did:
                    break
            if did:
                break
        if lost and not did and not net.online():      # אין אינטרנט בכלל. אם רק שירות אחד לא עונה, שאר התמונות ממשיכות והתמונה הזאת מנסה אחר כך
            raise lost[0][1]
        for j, e in lost:
            log("pictures: no answer:", p.name, e)
            j["next"] = time.time() + 300
        if did or lost:
            p.save_pics()
        return did

    def stopped(self, p, j, e, had):
        """שירות שסירב. מפתח לא מתאים או מכסה שנגמרה – ממשיכים בלי החשבון; עומס – מנסים שוב אחר כך. had = החשבון היה זמין בתחילת הצעד."""
        log("pictures:", p.name, j["st"], e)
        if j["st"] != "clip" and had and not self.painter():
            j["next"] = 0                  # החשבון, או המצייר שלו, נעצר עכשיו: התמונה הזאת עוברת מיד לדרך השנייה
            return True
        if e.why == "quota":
            j["next"] = e.until if j["st"] == "clip" else min(max(e.until, time.time() + 600), time.time() + 1800)
            p.save_pics()
            return False
        if e.why == "gone":                # לא אשמת התמונה, ולכן לא נספר ככישלון
            j.update(st="wait", rid=None, left=0, space=0, lost=j.get("lost", 0) + 1, next=0 if j.get("lost", 0) < 3 else time.time() + 1800, model=j.get("model", 0) + (e.text == "nobody"))
            return True
        if e.why == "bad":
            j.update(n=j.get("n", 0) + 1, seed=seed(), why=["השירות לא הצליח לצייר את התיאור הזה"])
            if j["st"] == "clip":
                j["st"] = "done"
            else:
                j["st"] = "fail" if j["n"] >= TRIES else "wait"
                j["crowd"] = int(had and j["n"] >= 2)          # המצייר של החשבון סירב פעמיים: מנסים אצל המתנדבים
            return True
        j["next"] = max(e.until, time.time() + 60)
        p.save_pics()
        return False

    def plan(self, p):
        """פעם אחת לסרטון: בחירת הרגעים מתוך קריאת כל המשפטים. רגע שהמשתמש נגע בו לא משתנה."""
        P = p.pics()
        t = P.get("plan") or {}

        def taken():
            return p.doc()["touched"].get("broll") or any(p._held(m) for m in p.doc()["broll"])
        if t.get("done") or t.get("n", 0) >= 2 or time.time() < t.get("next", 0):
            return False
        with p.lock:                       # התשובה היא לפי מספרי שורות: מפרשים אותה לפי המסמך שנשלח, גם אם בינתיים ערכו אותו
            if taken():
                P["plan"] = {"done": 1, "t": time.time(), "got": 0}
                return False
            d, segs = copy.deepcopy(p.doc()), list(p.segs())
        try:
            rows = moments.from_plan(d, segs, ask_plan(p, d, segs))
            with p.lock:
                P["plan"] = {"done": 1, "t": time.time(), "got": len(rows)}
                if len(rows) >= 2 and not taken():
                    p.set_plan(rows)
        except Stop as e:
            log("plan:", p.name, e)
            P["plan"] = {"n": t.get("n", 0) + (e.why in ("bad", "away")), "next": time.time() + 90}
        p.save_pics()
        return True

    def still(self, p, m, j, auto=False):
        """תמונה אחת: מהספרייה, מהחשבון, או מהמתנדבים. נבדקת, ומשובצת."""
        kid, b, rec = m.get("kid"), None, None
        rule = knowledge.BY_ID[kid][5] if kid in knowledge.BY_ID else ""
        if not j.get("en"):
            if not (m.get("en") or m.get("scene")):
                if not self.cloud():
                    j.update(st="need")
                    return True
                try:
                    he, en, motion = ask_scene(p, m)
                except Stop as e:
                    if e.why != "away":
                        raise
                    j.update(st="need")
                    return True
                p.describe_ai(m["id"], he, en, motion)
                j.update(en=en, motion=motion)
            else:
                j.update(en=describe(m), motion=m.get("motion") or "")
            if BAN.search(drop_negatives(j["en"])) and kid not in PRECISE and not m.get("user"):
                j.update(st="fail", why=["התיאור לא מתאים"])
                return True
        if j["st"] == "wait" and not j.get("user") and not j.get("n"):
            row = self.shelf(p, m, fresh=self.painter())
            if row:
                return self.put(p, m, j, p.from_library(row))
        account = self.painter() and not j.get("crowd")
        if j["st"] == "asked" and account:                  # בינתיים חובר חשבון: לא צריך לחכות בתור
            threading.Thread(target=services.crowd_drop, args=(j["rid"],), daemon=True).start()
            j.update(st="wait", rid=None)
        if j["st"] == "asked":
            b, left = services.crowd_look(j["rid"])
            age = time.time() - j["t"]
            left = max(45, j["eta"] - age) if j.get("eta") else left          # ההערכה למצייר הזה מדויקת מההערכה הכללית
            if b is None and age > 40 and age + left > services.CROWD_LIFE and not j.get("space") and not services.resting("spaces"):
                j["space"] = 1             # שעה עמוסה: ההזמנה תפוג לפני שיגיע תורה. לוקחים תמונה אחת מהמכסה היומית של ההדגמות
                try:
                    b = services.space_still(prompt(j["en"]))
                    threading.Thread(target=services.crowd_drop, args=(j["rid"],), daemon=True).start()
                except (Stop, net.Offline) as e:
                    log("pictures: no quick way:", e)
            if b is None:
                j["left"], j["next"] = left, time.time() + min(90, max(15, left / 3))
                if time.time() - j["t"] > 5400:             # התור תקוע: לא מחכים לנצח
                    services.crowd_drop(j["rid"])
                    j.update(st="wait", rid=None, model=j.get("model", 0) + 1)
                p.pics_rev += 1
                return False
        elif account:
            b = services.paint(prompt(j["en"]), j["seed"])
        elif auto:
            j.update(st="fail", why=["השירות לא הצליח לצייר את התיאור הזה"])
            return True
        else:
            try:
                rid, model = services.crowd_ask(prompt(j["en"]), j["seed"], j.get("model", 0))
                eta = services.crowd_eta(model)
                j.update(st="asked", rid=rid, model=model, t=time.time(), next=time.time() + 45, eta=eta, left=eta or 1500)
                if not self.current(p, m, j):
                    services.crowd_drop(rid)
                return True
            except (Stop, net.Offline) as e:
                try:
                    b = services.space_still(prompt(j["en"]))
                except Stop:
                    if isinstance(e, net.Offline):          # הקשר נפל, והשירות השני סתם בהפסקה: זו לא אשמת התמונה
                        raise e
                    raise
        im = whole(b)
        ok, why = (False, ["קובץ פגום"]) if im is None else (None, [])
        if im is not None and self.cloud():
            try:
                ok, why = judge([jpg(im)], j["en"], rule)
            except Stop as e:
                log("judge:", e)
        if ok is False:
            log("picture refused:", p.name, m.get("scene", "")[:50], why)
            j.update(n=j.get("n", 0) + 1, seed=seed(), why=why, st="wait", rid=None)
            if j["n"] >= TRIES:
                j["st"] = "fail"
            return True
        sure = "eyes" if ok and kid not in PRECISE else ""
        if auto and not sure:
            j.update(st="fail", why=["לא נבדקה"])
            return True
        tmp = DATA / ("pic-%d.png" % threading.get_ident())
        try:
            tmp.write_bytes(cv2.imencode(".png", im)[1].tobytes())
            rec = p.add_file(tmp, "תמונה שהמערכת יצרה.png", ai=1, ok=sure, kid=kid, seed=j["seed"])
        finally:
            tmp.unlink(missing_ok=True)
        return self.put(p, m, j, rec)

    @staticmethod
    def current(p, m, j):
        """העבודה הזאת עדיין זו שהרגע מחכה לה. בזמן שהציור נעשה המשתמש יכול היה לבקש אחרת, לשנות את התיאור או לשים קובץ משלו."""
        return p.pics()["jobs"].get(m["id"]) is j

    def put(self, p, m, j, rec):
        with p.lock:
            if not self.current(p, m, j):
                return True
            here = p.place_ai(m["id"], rec["id"], j.pop("old", None))
            moving = here and rec["kind"] == "image" and rec.get("ai") and rec.get("ok") != "user"
            j.update(st="clip" if moving else "done", still=rec["id"], why=[], left=0, next=0)
        return True

    @staticmethod
    def shelf(p, m, fresh):
        """תמונה שכבר אושרה למושג הזה. כשאפשר ליצור חדשה – המדף משמש רק לדברים שדורשים דיוק."""
        kid, rows = m.get("kid"), p.shelf(m)
        if not rows or (fresh and kid not in PRECISE):
            return None
        return rows[0] if kid in PRECISE or time.time() - rows[0].get("used", 0) > 30 * 86400 else None

    def clip(self, p, m, j, auto=False):
        """התמונה מתחילה לזוז. לא נוגעים בתמונה שהמשתמש כבר אישר, ובלי מכסה – נשארים עם התמונה, שנעה בעדינות גם כך."""
        rec = p.files().get(m.get("file") or "")
        if not rec or not rec.get("ai") or rec["kind"] != "image" or rec["id"] != j.get("still") or (rec.get("ok") == "user" and not j.get("move")):
            j["st"] = "done"
            return True
        rest = services.resting("spaces")
        if rest:
            j["next"] = rest
            p.save_pics()
            return False
        im = compose.read_image(p.media / rec["file"])
        need = next((e - s for x, s, e in moments.placed(p.doc(), p.segs()) if x["id"] == m["id"]), 3.0)
        b, host = services.space_clip(jpg(im), movement(m if m.get("motion") else j, j.get("en") or describe(m)), min(4.5, max(2.2, need + 0.3)))
        base = DATA / ("clip-%d" % threading.get_ident())
        raw, out = base.with_suffix(".in.mp4"), base.with_suffix(".mp4")
        try:
            raw.write_bytes(b)
            try:
                polish(raw, out)
            except ToolError as e:
                raise Stop("bad", "clip %s" % str(e)[:80]) from e
            ok, why = None, []
            if self.cloud():
                try:
                    kid = m.get("kid")
                    ok, why = judge([jpg(f, 540, 960) for f in frames_of(out)], j.get("en") or describe(m), knowledge.BY_ID[kid][5] if kid in knowledge.BY_ID else "", clip=True)
                except Stop as e:
                    log("judge:", e)
            if ok is False or (auto and not ok):
                log("clip refused:", p.name, why)
                j.update(cn=j.get("cn", 0) + 1, cwhy=why)
                if j["cn"] >= CLIP_TRIES or auto:
                    j["st"] = "done"
                return True
            r2 = p.add_file(out, "קטע שהמערכת יצרה.mp4", ai=1, ok="eyes" if ok and m.get("kid") not in PRECISE else "", kid=m.get("kid"), still=rec["id"], by=host)
        finally:
            raw.unlink(missing_ok=True)
            out.unlink(missing_ok=True)
        with p.lock:                        # אושרה בינתיים כמו שהיא, או הוחלפה: הקטע לא דוחף אותה הצידה
            now = p.files().get(rec["id"]) or {}
            if self.current(p, m, j) and (j.get("move") or now.get("ok") != "user"):
                p.place_ai(m["id"], r2["id"], rec["id"])
            j.update(st="done", clip=r2["id"])
        log("clip ready:", p.name, host)
        return True

    # ---------- סרטון שיוצא לבד ----------
    def finish(self, p, limit=600, tick=None):
        """המערכת עובדת לבד: מחכים עד עשר דקות לתמונות שנבדקו. מה שלא הגיע או לא עבר – נשאר על הדובר."""
        t0 = time.time()
        end = t0 + limit
        while settings()["pics"] and self.painter() and time.time() < end and not self.engine.stop and not self.engine.cancel.is_set():
            with self.work:
                try:
                    did = self.step(p, auto=True)
                except net.Offline as e:
                    log("pictures: offline", e)
                    break
                except Exception:  # noqa: BLE001 – קובץ פגום שהגיע מהשירות, למשל: הסרטון יוצא עם מה שכבר נכנס
                    log_exc("pictures")
                    break
            if tick:
                tick(min(0.99, (time.time() - t0) / limit))
            if not did:                    # עומס רגעי: מחכים, אם יש למה ונשאר זמן
                t = p.pics().get("plan") or {}
                soon = [j.get("next", 0) for _, j in self.wanted(p, every=True) if j["st"] != "clip"] + ([] if t.get("done") or t.get("n", 0) >= 2 else [t.get("next", end)])
                if not soon or min(soon) >= end or min(soon) > time.time() + 250:       # אין טעם לעכב סרטון מוכן בשביל שירות שלא עונה
                    break
                time.sleep(min(2.0, max(0.2, min(soon) - time.time())))
        F = p.files()                       # ביטחון נוסף: תמונה שלא נבדקה לא יוצאת לבד
        for m in p.doc()["broll"]:
            f = F.get(m.get("file") or "")
            if f and f.get("ai") and not f.get("ok"):          # קטע שלא נבדק: חוזרים לתמונה שממנה נוצר, אם היא מאושרת
                still = F.get(f.get("still") or "") or {}
                p.place_ai(m["id"], still["id"] if still.get("ok") else None, f["id"])

    # ---------- בקשות מהמסך ----------
    def again(self, p, mid, new=False):
        """תמונה אחרת לרגע הזה (או תמונה ראשונה, או לפי תיאור חדש). הקיימת נשארת עד שהחדשה מוכנה."""
        with p.lock:
            m = next(x for x in p.doc()["broll"] if x["id"] == mid)
            if m.pop("noai", None):
                p.save()
            P = p.pics()
            was = P["jobs"].get(mid) or {}
            if was.get("st") == "asked" and was.get("rid"):
                threading.Thread(target=services.crowd_drop, args=(was["rid"],), daemon=True).start()
            P["jobs"][mid] = {"st": "wait", "n": 0, "seed": seed(), "user": 1, "born": time.time(), "old": m.get("file")}
            if not new and was.get("en"):
                P["jobs"][mid].update(en=was["en"], motion=was.get("motion", ""))
            p.save_pics()
        self.wake()

    def calm(self, p, mid):
        """בלי תנועה: חוזרים מהקטע לתמונה שממנה הוא נוצר."""
        with p.lock:
            m = next(x for x in p.doc()["broll"] if x["id"] == mid)
            f = p.files().get(m.get("file") or "") or {}
            if f.get("still"):
                p.place_ai(mid, f["still"], f["id"])
                p.mark_file(f["still"], ok="user")
                (p.pics()["jobs"].get(mid) or {}).update(st="done")
                p.save_pics()


def sweep():
    """שאריות של עבודה שנקטעה."""
    for f in list(DATA.glob("pic-*.png")) + list(DATA.glob("clip-*.mp4")):
        try:
            if time.time() - f.stat().st_mtime > 3600:
                os.unlink(f)
        except OSError:
            pass
