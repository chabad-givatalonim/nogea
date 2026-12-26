# -*- coding: utf-8 -*-
"""מנגינה מתחת לדיבור. הדיבור תמיד מעל: המנגינה שקטה ממנו בהפרש קבוע, מפנה מקום לתחום של הקול, ונגמרת יחד עם המילה האחרונה."""
import datetime
import hashlib
import os
import shutil
import threading
import time
from pathlib import Path

import numpy as np

import audio
from common import AUDIO_EXT, FFMPEG, LOW_PRIORITY, MUSIC_DIR, SHARED, VIDEO_EXT, ToolError, log, read_json, run, safe_name, settings, write_json
from media import probe, read_wav, write_wav

LEVELS = {"soft": 23.0, "mid": 18.0, "strong": 13.0}          # בכמה דציבלים המנגינה שקטה מהדיבור
NAMES = {"soft": "עדינה", "mid": "רגילה", "strong": "מורגשת"}
TOP = LEVELS["strong"]
SPEECH = -14.0                 # עוצמת הדיבור שהמנגינה נבנית ביחס אליה
LIFT = 4.0                     # בהפסקה ארוכה בדיבור המנגינה עולה מעט
FADE = (0.4, 1.6)              # כניסה, ויציאה יחד עם המילים האחרונות
LOOP = 1.5                     # מנגינה קצרה מהסרטון: הסוף עובר ברכות להתחלה
SR = audio.SR
PLAYS = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".oga", ".opus", ".flac", ".mp4", ".webm"}          # מה שהדפדפן מנגן כמו שהוא
NOTES = SHARED / "tunes.json"  # מה שכבר נבדק בכל קובץ: אורך, איפה הנגינה מתחילה, וצורת הגל
CACHE = SHARED / "tunes"       # עותקים זמניים להאזנה
_lock, _build = threading.RLock(), threading.Lock()


# ---------- התיקייה ----------
def find(rel):
    """קובץ שבתיקיית המנגינות, ורק בה."""
    f, home = (MUSIC_DIR / str(rel)).resolve(), MUSIC_DIR.resolve()
    if home not in f.parents or not f.is_file():
        raise ToolError("המנגינה לא נמצאת בתיקייה \"%s\"" % MUSIC_DIR.name)
    return f


def title(rel):
    return Path(rel).stem.replace("_", " ").strip()


def _sig(f):
    s = f.stat()
    return "%d-%d" % (s.st_size, s.st_mtime)


def _note(key, sig, **kw):
    with _lock:
        N = read_json(NOTES, {}) or {}
        r = N.get(key) if (N.get(key) or {}).get("sig") == sig else {"sig": sig}
        r.update(kw)
        N[key] = r
        write_json(NOTES, N)
        return r


def tunes(budget=2.5):
    """[{f, name, dir, dur}] לפי שם. קובץ שעוד לא נבדק נבדק עכשיו; אם יש הרבה כאלה, השאר בפעם הבאה."""
    N, out, t0 = read_json(NOTES, {}) or {}, [], time.time()
    for f in sorted(MUSIC_DIR.rglob("*"), key=lambda f: str(f).lower()):
        if f.name.startswith((".", "~")) or f.suffix.lower() not in AUDIO_EXT or not f.is_file():
            continue
        rel = f.relative_to(MUSIC_DIR).as_posix()
        r = N.get(rel)
        if (r is None or r["sig"] != _sig(f)) and time.time() - t0 < budget:
            try:
                i = probe(f)
                r = _note(rel, _sig(f), **({"dur": round(i["duration"], 1)} if i["has_audio"] and i["duration"] > 1 else {"bad": 1}))
            except (ToolError, OSError):
                r = {"bad": 1} if time.time() - f.stat().st_mtime < 20 else _note(rel, _sig(f), bad=1)          # אולי עוד מועתק: ננסה שוב בעוד רגע
        if not (r or {}).get("bad"):
            out.append({"f": rel, "name": title(rel), "dir": "" if f.parent == MUSIC_DIR else f.parent.name, "dur": (r or {}).get("dur")})
    return out


def look(f, key):
    """מקשיב לכל הקובץ פעם אחת: אורך, איפה הנגינה מתחילה ונגמרת, וצורת הגל לבחירת הקטע."""
    sig = _sig(f)
    r = (read_json(NOTES, {}) or {}).get(key) or {}
    if r.get("sig") == sig and r.get("bars"):
        return r
    x = np.frombuffer(run([FFMPEG, "-v", "error", "-nostdin", "-i", f, "-map", "0:a:0", "-ac", "1", "-ar", "4000", "-f", "s16le", "-"]), np.int16).astype(np.float32)
    n = len(x) // 200
    if n < 40:
        raise ToolError("לא מצאתי נגינה בקובץ %s" % f.name)
    e = np.sqrt((x[:n * 200].reshape(n, 200) ** 2).mean(1)) + 0.1              # עוצמה בכל 50 מילישניות
    on = np.flatnonzero(e > max(np.percentile(e, 90) / 32, 12))
    if not len(on):
        raise ToolError("בקובץ %s יש רק שקט" % f.name)
    k = min(240, n)
    bars = np.array([b.mean() for b in np.array_split(e, k)])
    return _note(key, sig, dur=round(len(x) / 4000, 2), lead=round(max(0.0, float(on[0]) * 0.05 - 0.05), 2), tail=round((float(on[-1]) + 1) * 0.05, 2),
                 bars=[int(v) for v in np.clip(100 * (bars / np.percentile(bars, 98)) ** 0.7, 3, 100)])


def keep(path, name):
    """קובץ שהגיע מהמחשב או מהאינטרנט נשמר בתיקיית המנגינות. לא דורסים קובץ קיים; אותו קובץ פעם שנייה הוא אותה מנגינה."""
    ext = Path(name).suffix.lower()
    if ext not in AUDIO_EXT | VIDEO_EXT:
        raise ToolError("הקובץ %s הוא לא מנגינה" % name)
    try:
        if not probe(path)["has_audio"]:
            raise ToolError("אין קול")
    except ToolError as e:
        raise ToolError("לא הצלחתי לפתוח את הקובץ %s" % name) from e
    stem, src = safe_name(Path(name).stem), Path(path)
    tmp = MUSIC_DIR / (".%s.part" % hashlib.sha1(str(path).encode()).hexdigest()[:12])
    try:
        if ext in VIDEO_EXT:                       # סרטון: לוקחים ממנו רק את הקול
            ext = ".m4a"
            run([FFMPEG, "-y", "-v", "error", "-nostdin", "-i", src, "-map", "0:a:0", "-vn", "-c:a", "aac", "-b:a", "192k", "-f", "mp4", tmp], priority=LOW_PRIORITY)
        else:
            shutil.copyfile(src, tmp)
        dst, k = MUSIC_DIR / (stem + ext), 2
        while dst.exists() and not _same(dst, tmp):
            dst = MUSIC_DIR / ("%s (%d)%s" % (stem, k, ext))
            k += 1
        if not dst.exists():
            os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)
    return dst.relative_to(MUSIC_DIR).as_posix()


def _same(a, b):
    if a.stat().st_size != b.stat().st_size:
        return False
    with open(a, "rb") as x, open(b, "rb") as y:
        while True:
            p, q = x.read(1 << 20), y.read(1 << 20)
            if p != q:
                return False
            if not p:
                return True


def playable(f):
    """להאזנה בדפדפן: הקובץ עצמו, או עותק בפורמט שהדפדפן מכיר."""
    if f.suffix.lower() in PLAYS:
        return f
    dst = CACHE / ("%s.wav" % hashlib.sha1(("%s|%s" % (f, _sig(f))).encode("utf-8")).hexdigest()[:16])
    with _build:
        if not dst.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            part = dst.with_suffix(".part")
            run([FFMPEG, "-y", "-v", "error", "-nostdin", "-i", f, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "32000", "-c:a", "pcm_s16le", "-f", "wav", part])          # בלי דחיסה: מוכן תוך רגע
            os.replace(part, dst)
    return dst


def sweep(limit=300_000_000):
    """עותקי ההאזנה הזמניים: נשארים האחרונים בלבד."""
    left = limit
    for f in sorted(CACHE.glob("*"), key=lambda f: f.stat().st_mtime, reverse=True) if CACHE.exists() else []:
        left -= f.stat().st_size
        if left < 0 or f.suffix == ".part":
            f.unlink(missing_ok=True)


# ---------- המנגינה של סרטון אחד ----------
def adopt(p, rel, level=None):
    """המנגינה שנבחרה לסרטון. נשמר עותק אצל הסרטון (בלי לתפוס מקום נוסף בדיסק), כדי שמחיקה מהתיקייה לא תפגע בו."""
    f = find(rel)
    r = look(f, rel)
    fid = "music-%s%s" % (hashlib.sha1(("%s|%s" % (rel, r["sig"])).encode("utf-8")).hexdigest()[:10], f.suffix.lower())
    p.media.mkdir(exist_ok=True)
    if not (p.media / fid).exists():
        try:
            os.link(f, p.media / fid)
        except OSError:
            shutil.copyfile(f, p.media / fid)
    _note(fid, _sig(p.media / fid), **{k: r[k] for k in ("dur", "lead", "tail", "bars")})          # אותו קובץ: אין צורך להקשיב לו שוב
    return {"file": fid, "name": rel, "dur": r["dur"], "start": r["lead"], "level": level if level in LEVELS else "mid"}


def change(p, d, op):
    """פעולה של המשתמש: בחירת מנגינה, הסרה, עוצמה, או מאיפה להתחיל."""
    m = d.get("music")
    if "name" in op:
        if not op["name"]:
            d.pop("music", None)
            return
        m = d["music"] = adopt(p, op["name"], (m or {}).get("level"))
    if not m:
        raise KeyError("music")
    m.pop("auto", None)
    if op.get("level") in LEVELS:
        m["level"] = op["level"]
    if op.get("start") is not None:
        m["start"] = round(min(max(0.0, float(op["start"])), max(0.0, m["dur"] - 3)), 2)


def quiet_days(day=None):
    """ימים שנוהגים בהם לא לשמוע נגינה. בהם המערכת לא מוסיפה מנגינה לבד; המשתמש יכול לבחור אחת בעצמו."""
    try:
        from pyluach import dates
        h = dates.HebrewDate.from_pydate(day or datetime.date.today())
    except Exception:  # noqa: BLE001
        return ""
    m, d = h.month, h.day                          # ניסן = 1
    if (m == 1 and d >= 22) or (m == 2 and d != 18) or (m == 3 and d <= 5):
        return "ספירת העומר"
    return "בין המצרים" if (m == 4 and d >= 17) or (m == 5 and d <= 10) else ""


def usual(p):
    """המנגינה הקבועה, לסרטון חדש. None = לא נבחרה כזאת, או שאלה ימים בלי נגינה."""
    s = settings().get("music")
    if not s or quiet_days():
        return None
    try:
        m = adopt(p, s["name"], s.get("level"))
    except (ToolError, OSError) as e:
        log("usual tune:", e)
        return None
    return dict(m, start=min(s.get("start", m["start"]), max(0.0, m["dur"] - 3)), auto=1)


def inside(video, bed, g):
    """בדיקה עצמית של הקובץ המוכן: בכמה דציבלים המנגינה שבתוכו שקטה מהדיבור. None = היא לא שם.
    משווים את הקובץ למנגינה עצמה במקומות השקטים, שבהם רק היא נשמעת."""
    pcm = lambda f: np.frombuffer(run([FFMPEG, "-v", "error", "-nostdin", "-i", f, "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "f32le", "-"]), np.float32)  # noqa: E731
    x, b = pcm(video), pcm(bed) * g
    n = min(len(x), len(b)) // 400
    if n < 20:
        return None
    x, b = x[: n * 400], b[: n * 400]
    e = (x.reshape(n, 400) ** 2).mean(1)
    calm, talk = np.repeat(e <= np.percentile(e, 20), 400), np.repeat(e >= np.percentile(e, 50), 400)
    q = np.where(calm, x, 0)
    b = np.roll(b, max(range(-80, 81), key=lambda k: float(np.dot(q, np.roll(b, k)))))          # הגבלת השיאים והדחיסה מזיזות כמה אלפיות שנייה
    r = float(np.dot(q, b) / (np.dot(b * calm, b) + 1e-9))
    if not 0.6 < r < 1.6:
        return None
    return round(10 * float(np.log10((x[talk] ** 2).mean() / (r * r * (b[talk] ** 2).mean() + 1e-12))))


def gain(m):
    """כמה להנמיך את הקובץ המוכן, שנבנה בעוצמה הגבוהה ביותר. שינוי עוצמה לא דורש להכין אותו שוב."""
    return 10 ** ((TOP - LEVELS.get(m.get("level"), LEVELS["mid"])) / 20)


# ---------- המיקס ----------
# פחות בס וקצת פחות בתחום שבו מבינים מילים: הדיבור נשאר ברור גם כשהמנגינה מתחתיו
ROOM = "highpass=f=70,equalizer=f=2400:t=q:w=0.8:g=-4.5,equalizer=f=350:t=q:w=1:g=-1.5"


def _decode(f, start, seconds):
    raw = run([FFMPEG, "-v", "error", "-nostdin", "-ss", "%.3f" % start, "-t", "%.3f" % seconds, "-i", f, "-map", "0:a:0", "-vn", "-ac", "2", "-ar", SR, "-af", ROOM, "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def _fill(f, m, need):
    """הקטע שנבחר, ואם המנגינה נגמרת לפני הסרטון היא חוזרת להתחלה בלי שיורגש חיבור."""
    r = look(f, m["file"])
    x, k, one = _decode(f, m["start"], min(need / SR, max(0.5, r["tail"] - m["start"]))), int(LOOP * SR), None
    while len(x) < need:
        if one is None:
            one = _decode(f, r["lead"], r["tail"] - r["lead"])
        c = min(k, len(x) // 3, len(one) // 3)
        if c < 1:
            raise ToolError("המנגינה קצרה מדי")
        w = np.linspace(0, 1, c, dtype=np.float32)[:, None]
        x = np.concatenate([x[:-c], x[-c:] * np.sqrt(1 - w) + one[:c] * np.sqrt(w), one[c:]])
    return x[:need]


def _steady(x):
    """עוצמה אחידה לאורך הקטע: פזמון חזק יורד ומקום שקט עולה, לאט ובלי שישמעו."""
    b = SR // 10
    n = len(x) // b
    if n < 10:
        return x
    p = (x[: n * b].reshape(n, b * 2) ** 2).mean(1)
    w = np.hanning(33)[1:-1]
    s = np.convolve(np.pad(p, 15, mode="edge"), w / w.sum(), "valid")
    lv = 10 * np.log10(s + 1e-9)
    good = lv > lv.max() - 30
    g = np.where(good, np.clip((np.median(lv[good]) - lv) * 0.7, -9, 6), 0.0)
    return x * np.interp(np.arange(len(x)) / b, np.arange(n) + 0.5, 10 ** (g / 20)).astype(np.float32)[:, None]


def _pauses(voice):
    """כמה להרים את המנגינה בכל רגע: בהפסקה של יותר מחצי שנייה היא עולה מעט, וחוזרת לפני שהדיבור ממשיך."""
    h = SR // 100
    n = len(voice) // h
    e = 10 * np.log10((voice[: n * h].reshape(n, h) ** 2).mean(1) + 1e-10)
    talk = np.flatnonzero(e > np.percentile(e, 90) - 27)
    t, d = np.arange(n), np.full(n, 0.0)
    if len(talk):
        i = np.searchsorted(talk, t)
        before = np.where(i > 0, t - talk[np.maximum(i, 1) - 1], 999)
        after = np.where(i < len(talk), talk[np.minimum(i, len(talk) - 1)] - t, 999)
        d = np.minimum(before, after) / 100.0
        d[t > talk[-1]] = 0
        d[t < talk[0]] = 0
    return np.interp(np.arange(len(voice)) / h, t + 0.5, LIFT * np.clip((d - 0.22) / 0.4, 0, 1))


def key(m, segs):
    return hashlib.sha1(repr([segs, m["file"], round(m["start"], 2), 3]).encode()).hexdigest()[:12]


def bed(p, m, segs):
    """קובץ המנגינה של הסרטון: באורך שלו, ובעוצמה מוכנה ביחס לדיבור. אותו קובץ נשמע במסך הבדיקה ונכנס לסרטון הסופי."""
    out = p.work / ("bed-%s.wav" % key(m, segs))
    with _build:
        if out.exists():
            os.utime(out)
            return out
        f = p.media / m["file"]
        if not f.exists():
            raise ToolError("קובץ המנגינה חסר. כדאי לבחור אותה שוב")
        voice, sr = read_wav(p.work / "voice_clean.wav")
        if sr != SR:
            raise ToolError("bad sample rate")
        voice = audio.assemble(voice, segs)
        x, tmp = _steady(_fill(f, m, len(voice))), p.work / ("bed-%s.tmp.wav" % key(m, segs))
        try:
            pk = float(np.abs(x).max()) or 1.0
            write_wav(tmp, x * (0.9 / pk), SR)
            lv = audio.measure(tmp)["lufs"]
        finally:
            tmp.unlink(missing_ok=True)
        if lv < -60:
            raise ToolError("בקטע הזה של המנגינה יש שקט. כדאי לבחור קטע אחר")
        n = len(x)
        a, b = min(n, int(FADE[0] * SR)), min(n, int(FADE[1] * SR))
        env = 10 ** (_pauses(voice) / 20)
        env[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2
        env[n - b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
        write_wav(out, x * (0.9 / pk * 10 ** ((SPEECH - TOP - lv) / 20) * env).astype(np.float32)[:, None], SR)
        for q in sorted(p.work.glob("bed-*.wav"), key=lambda q: q.stat().st_mtime, reverse=True)[4:]:
            try:
                q.unlink()
            except OSError:
                pass                               # עוד מתנגן בדפדפן; יימחק בפעם הבאה
        return out
