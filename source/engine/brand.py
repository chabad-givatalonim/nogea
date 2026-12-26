# -*- coding: utf-8 -*-
"""לוגו ופרטים: מה שהמשתמש החליף בעצמו (הסמלים, הלוגו המונפש, הצבעים, הפינה, ההאשטגים ושורת הסיום).
הקבצים המקוריים שלו לא משתנים אף פעם. כאן נשמר עותק מותאם של הלוגו החדש, ו"להחזיר את המקורי" רק מוחק אותו."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

import numpy as np

from common import APP, FFMPEG, KIT, OUT_DIR, ROOT, SHARED, SYS, VIDEO_EXT, ToolError, read_json, run, write_json

HOME, KITTED = SHARED / "brand", KIT / "brand"          # KITTED = לוגו ופרטים שנארזו בתוך הסקיל עצמו
FILE = "brand.json"
TAGS = ["#נוגע_בפרשה", "#חבד", "#כפר_יונה"]
DEFAULT = {"hi": "#ffcb47", "box": "#0a1a34", "corner": True, "side": "auto", "tags": TAGS, "ending": "", "hats": True}          # hats = לכל גבר בתמונות יש כיסוי ראש (people.py)
MAIN = {"nogea": "הלוגו הראשי", "chabad": "הלוגו השני", "anim": "הלוגו המונפש"}
COLORS = {"צהוב": "#ffcb47", "זהב": "#e9b949", "כתום": "#ff9f3f", "אדום": "#ff6b5e", "ורוד": "#ff9ac1", "סגול": "#c9a5ff", "תכלת": "#7fd4ff", "טורקיז": "#5fe0d3", "ירוק": "#8be38b", "לבן": "#ffffff",
          "כחול כהה": "#0a1a34", "כחול": "#12377a", "שחור": "#101010", "בורדו": "#4d0a1c", "ירוק כהה": "#0d3b26", "חום": "#3b2413", "סגול כהה": "#2f1650", "אפור כהה": "#26292e"}
# איפה רואים כל לוגו: (גודל התמונה, החלק שנראה ממנה). אותן מידות של web/stage.css, ולכן העיצוב לא משתנה כשמחליפים לוגו
SPOTS = {"nogea": ((744, 744), (72, 75, 672, 675)), "disc": ((812, 812), (56, 59, 756, 760)),
         "chabad": ((1196, 1196), (74, 230, 1122, 1042)), "chabad_cover": ((1200, 1200), (34, 230, 1166, 878))}
PARTS = {"nogea": ("nogea", "disc"), "chabad": ("chabad", "chabad_cover")}
_lock, _memo = threading.RLock(), {}


# ---------- מה שמור ----------
def _dir():
    return HOME if (HOME / FILE).exists() or not (KITTED / FILE).exists() else KITTED


def own():
    """רק מה שהוחלף."""
    f = _dir() / FILE
    try:
        s = f.stat()
        key = (str(f), s.st_mtime_ns, s.st_size)
    except OSError:
        return {}
    with _lock:
        if _memo.get("key") != key:
            _memo.update(key=key, val=read_json(f, {}) or {})
        return _memo["val"]


def get(key):
    v = own().get(key)
    return DEFAULT[key] if v is None else v


def sig():
    """טביעת אצבע של כל מה שמשפיע על המראה של הסרטון. ריק = הכול כמו במקור."""
    B = {k: v for k, v in own().items() if k in ("nogea", "chabad", "anim", "hi", "box", "corner")}
    return hashlib.sha1(json.dumps(B, sort_keys=True).encode()).hexdigest()[:10] if B else ""


def file(kind):
    """הקובץ שהמשתמש החליף, או None אם הלוגו הזה הוא המקורי."""
    if kind == "anim":
        a = own().get("anim") or {}
        f = _dir() / a["file"] if a.get("file") else None
    else:
        main = "nogea" if kind in PARTS["nogea"] else "chabad"
        f = _dir() / own()[main][kind] if own().get(main) else None
    return f if f and f.exists() else None


def no_anim():
    """בלי הלוגו המונפש: המשתמש ביקש, או שהלוגו הראשי הוחלף והסרטון הקצר עוד מראה את הישן."""
    a = own().get("anim") or {}
    return bool(a.get("off") or (file("nogea") and not file("anim")))


def _save(change):
    with _lock:
        src = _dir()
        HOME.mkdir(parents=True, exist_ok=True)
        if src == KITTED:                                      # שינוי ראשון בשיחה: ממשיכים ממה שנארז בסקיל
            for f in KITTED.iterdir():
                shutil.copyfile(f, HOME / f.name)
        B = dict(read_json(HOME / FILE, {}) or {})
        for k, v in change.items():
            if v is None:
                B.pop(k, None)
            else:
                B[k] = v
        write_json(HOME / FILE, B)
        used = json.dumps(B)
        for f in HOME.iterdir():                               # לוגו שהוחלף שוב: העותק הקודם כבר לא נחוץ
            if f.name != FILE and f.name not in used and time.time() - f.stat().st_mtime > 3600:
                f.unlink(missing_ok=True)
    return B


# ---------- צבעים ----------
def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def look():
    """הצבעים, לציור ישיר: הדגשה, רקע הכתובית, והגוון הכהה של השער."""
    box = rgb(get("box"))
    return {"hi": rgb(get("hi")), "box": box, "deep": box, "shade": (8, 22, 46) if get("box") == DEFAULT["box"] else tuple(int(round(v * 0.87)) for v in box)}


def css():
    """אותם צבעים, כמשתנים של web/stage.css"""
    L = look()
    return {"--hi": get("hi"), "--box": "%d,%d,%d" % L["box"], "--shade": "%d,%d,%d" % L["shade"]}


def contrast(a, b):
    def lum(c):
        v = [x / 255 / 12.92 if x <= 10 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((lum(a), lum(b)))
    return (y + 0.05) / (x + 0.05)


def color(s):
    """'#ffcb47', 'ffcb47' או שם בעברית."""
    s = str(s).strip().lower()
    s = COLORS.get(s, s)
    m = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})", s)
    if not m:
        raise ToolError("צבע כותבים כך: #ffcb47, או בשם: %s" % ", ".join(COLORS))
    h = m.group(1)
    return "#" + (h if len(h) == 6 else "".join(c * 2 for c in h))


# ---------- פרטים ----------
def details(j):
    """מעדכן צבעים, פינה, כיסוי ראש בתמונות, האשטגים ושורה קבועה. ערך ריק מחזיר למקורי. הכול נבדק לפני שמשהו נשמר."""
    out = {}
    for k in ("hi", "box"):
        if k in j:
            out[k] = color(j[k]) if j[k] else None
    if "hi" in out or "box" in out:
        hi, box = (out[k] or DEFAULT[k] if k in out else get(k) for k in ("hi", "box"))
        if contrast((255, 255, 255), rgb(box)) < 4.5:
            raise ToolError("הרקע הזה בהיר מדי: האותיות של הכתובית לבנות, ולא יקראו אותן. צריך צבע כהה יותר")
        if contrast(rgb(hi), rgb(box)) < 3:
            raise ToolError("צבע ההדגשה כמעט לא נראה על הרקע של הכתובית. צריך צבע בהיר יותר")
    for k in ("corner", "hats"):
        if k in j:
            out[k] = None if j[k] in (True, None, "") else False
    if "side" in j:
        if j["side"] not in ("auto", "right", "left", None, ""):
            raise ToolError("הצד של הלוגו: auto / right / left")
        out["side"] = None if j["side"] in ("auto", None, "") else j["side"]
    if "tags" in j:
        t = j["tags"] or []
        t = re.split(r"[\s,]+", t) if isinstance(t, str) else t
        t = ["#" + re.sub(r"\W", "", re.sub(r"[-־]", "_", str(x))) for x in t if re.sub(r"[\W_]", "", str(x))]
        t = list(dict.fromkeys(t))
        if len(t) > 6:
            raise ToolError("עד שישה האשטגים קבועים. אליהם מתווספים הפרשה והנושא של הסרטון")
        out["tags"] = None if not t or t == TAGS else t
    if "ending" in j:
        e = re.sub(r"[ \t]+", " ", str(j["ending"] or "")).strip()
        if len(e) > 200:
            raise ToolError("השורה הקבועה ארוכה מדי (עד 200 תווים)")
        out["ending"] = e or None
    for k in ("hi", "box"):
        if out.get(k) == DEFAULT[k]:
            out[k] = None
    if out:
        _save(out)
    return out


# ---------- לוגו חדש ----------
def _open(path, name=""):
    from PIL import Image, ImageOps
    if Path(name or path).suffix.lower() in (".svg", ".pdf", ".ai", ".eps", ".psd"):
        raise ToolError("קובץ כזה לא נפתח כאן. לשמור את הלוגו כ-PNG או JPG ולנסות שוב")
    try:
        im = Image.open(path)
        im.seek(0)
        im = ImageOps.exif_transpose(im)
    except Exception:  # noqa: BLE001 – HEIC מהטלפון, למשל: ffmpeg פותח אותו
        import io
        try:
            im = Image.open(io.BytesIO(run([FFMPEG, "-v", "error", "-nostdin", "-i", path, "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"])))
        except Exception as e:  # noqa: BLE001
            raise ToolError("לא הצלחתי לפתוח את הלוגו. צריך קובץ תמונה: PNG או JPG") from e
    im = im.convert("RGBA")
    if max(im.size) > 2400:
        im.thumbnail((2400, 2400), Image.LANCZOS)
    return im


def _study(im):
    """מפריד את הלוגו מהרקע שלו: (הלוגו חתוך, הצבע שמתאים מאחוריו, תמונה מלאה עד הקצה)."""
    q = np.asarray(im)
    a, c3 = q[..., 3], q[..., :3].astype(np.float32)

    def crop(on):
        rows, cols = np.flatnonzero(on.mean(1) > 0.002), np.flatnonzero(on.mean(0) > 0.002)
        if not len(rows) or not len(cols):
            raise ToolError("לא רואים לוגו בתמונה הזאת: היא ריקה או בצבע אחד")
        return im.crop((int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1))
    if (a < 200).mean() > 0.005:                                # רקע שקוף
        on = a > 100
        if on.mean() < 0.0005:
            raise ToolError("הקובץ שקוף כולו, ואין בו לוגו")
        lum = (c3 * (0.299, 0.587, 0.114)).sum(2)[on]
        return crop(a > 24), rgb(get("box")) if (lum > 205).mean() > 0.6 else (255, 255, 255), False          # לוגו לבן מקבל רקע כהה
    k = max(2, round(min(im.size) * 0.012))
    edge = np.concatenate([c3[:k].reshape(-1, 3), c3[-k:].reshape(-1, 3), c3[:, :k].reshape(-1, 3), c3[:, -k:].reshape(-1, 3)])
    back = np.median(edge, 0)
    if (np.abs(edge - back).max(1) > 26).mean() < 0.06:         # רקע אחיד: הלוגו נחתך ממנו, והרקע שלו ממשיך
        return crop(np.abs(c3 - back).max(2) > 30), tuple(int(round(v)) for v in back), False
    return im, (255, 255, 255), True


def _place(im, back, full, kind):
    """מניח את הלוגו בדיוק באזור שנראה בסרטון, עם אוויר מסביב, ובעיגול – כולו בתוך העיגול."""
    from PIL import Image
    size, (x0, y0, x1, y1) = SPOTS[kind]
    w, h, vw, vh = im.width, im.height, x1 - x0, y1 - y0
    cx, cy = w / 2, h / 2
    if full and (kind in ("nogea", "disc") or 0.8 < (w / h) / (vw / vh) < 1.25):
        s = max(vw / w, vh / h) * 1.01                         # תמונה שממלאת את הכול
    elif kind == "disc":
        ys, xs = np.nonzero(np.asarray(im)[..., 3] > 60) if not full else (np.array([0, h]), np.array([0, w]))
        if np.asarray(im)[..., 3].min() > 60:                  # רקע אחיד: מודדים רק את הלוגו עצמו
            far = np.abs(np.asarray(im)[..., :3].astype(int) - np.array(back)).max(2) > 30
            ys, xs = np.nonzero(far)
        s = vw / 2 * 0.90 / max(1.0, float(np.hypot(xs - cx, ys - cy).max()))
    else:
        s = min(vw * 0.88 / w, vh * (0.88 if kind == "nogea" else 0.86) / h)
    new = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
    page = Image.new("RGBA", size, tuple(back) + (255,))
    page.paste(new, (round((x0 + x1) / 2 - new.width / 2), round((y0 + y1) / 2 - new.height / 2)), new)
    return page.convert("RGB")


def put(kind, path, name=""):
    """לוגו חדש במקום אחד מהשלושה. מחזיר הערה למשתמש, או ריק."""
    path, name = Path(path), name or Path(path).name
    if kind not in MAIN:
        raise ToolError("איזה לוגו: %s" % " / ".join(MAIN))
    mark = hashlib.sha1(path.read_bytes()).hexdigest()[:8]
    HOME.mkdir(parents=True, exist_ok=True)
    if Path(name).suffix.lower() in VIDEO_EXT or kind == "anim":
        if kind == "chabad":
            raise ToolError("הלוגו השני הוא תמונה, לא סרטון")
        import media
        i = media.probe(path)
        if not i["has_video"] or i["duration"] < 0.5:
            raise ToolError("לוגו מונפש הוא קובץ סרטון קצר (mp4)")
        f = "anim-%s.mp4" % mark                                # עותק קטן, שנפתח בכל דפדפן ונכנס גם לתוך הסקיל
        part = HOME / ("part-%s.mp4" % mark)
        import stage
        if hashlib.md5(path.read_bytes()).hexdigest() in stage.ANIM:          # הלוגו המונפש המקורי: מוכר לפי תוכנו, ולכן נשאר כמו שהוא
            shutil.copyfile(path, part)
        else:
            run([FFMPEG, "-y", "-v", "error", "-nostdin", "-t", "4", "-i", path, "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", "fps=30,scale='min(900,iw)':'min(900,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,format=yuv420p",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-movflags", "+faststart", part])
        os.replace(part, HOME / f)
        _save({"anim": {"file": f, "name": name}})
        note = [] if kind == "anim" else ["זה סרטון, ולכן הוא נכנס כלוגו המונפש שבסוף. בפינה ובשער נשאר הלוגו הקודם: להם צריך תמונה"]
        if i["duration"] > 4:
            note.append("רואים רק את שלוש השניות הראשונות שלו")
        return ". ".join(note)
    im, back, full = _study(_open(path, name))
    rec = {"name": name}
    for part in PARTS[kind]:
        rec[part] = "%s-%s.png" % (part, mark)
        tmp = HOME / (rec[part] + ".part")
        _place(im, back, full, part).save(tmp, "PNG")
        os.replace(tmp, HOME / rec[part])
    anim = own().get("anim") or {}
    was = kind == "nogea" and not no_anim() and not anim.get("file")
    _save({kind: rec})
    note = []
    if min(im.size) < 180:
        note.append("הלוגו קטן (%dx%d), ולכן הוא עלול להיראות מטושטש. אם יש קובץ גדול יותר, הוא עדיף" % im.size)
    if was:
        note.append("בעיגול שבסוף יופיע הלוגו החדש בלי הנפשה, כי הסרטון הקצר מראה את הלוגו הישן. אפשר לתת סרטון חדש")
    return ". ".join(note)


def drop(kind):
    """בלי הלוגו המונפש."""
    if kind != "anim":
        raise ToolError("אפשר להוריד רק את הלוגו המונפש, או את הלוגו שבפינה (corner)")
    _save({"anim": {"off": True}})


def reset(*kinds):
    """חזרה למקור. בלי פירוט – הכול."""
    bad = [k for k in kinds if k not in MAIN and k not in DEFAULT]
    if bad:
        raise ToolError("אין פרט בשם %s" % bad[0])
    _save({k: None for k in kinds or (*MAIN, *DEFAULT)})


def pack():
    """קובץ סקיל אחד לצ'אט, עם הלוגו, הפרטים והמילים שנלמדו כאן: שם כל שיחה מתחילה מהסקיל כפי שהועלה. מחזיר את הנתיב."""
    import zipfile

    import learn
    inside = APP.name == "engine"                              # רצים מתוך הסקיל עצמו, ולא במערכת המותקנת
    src = SYS if inside else ROOT / ".claude" / "skills" / "nogea-video-edit"
    if not (src / "SKILL.md").is_file():
        raise ToolError("הסקיל לא נמצא בתיקייה %s" % src)
    out = (OUT_DIR if inside else SYS / "סקיל") / "nogea-video-edit.skill"
    out.parent.mkdir(parents=True, exist_ok=True)
    part, d = out.with_name(out.name + ".part"), _dir()
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob("*")):
            rel = f.relative_to(src)
            if f.is_file() and "__pycache__" not in rel.parts and rel.parts[0] not in ("evals", "nogea-work") and rel.parts[:2] not in (("assets", "brand"), ("assets", learn.PATH.name)):
                z.write(f, "nogea-video-edit/" + rel.as_posix())
        for f in sorted(d.iterdir()) if d.exists() else []:
            if f.name == FILE or f.name in str(own()):
                z.write(f, "nogea-video-edit/assets/brand/" + f.name)
        if learn.file().exists():
            z.write(learn.file(), "nogea-video-edit/assets/" + learn.PATH.name)
    os.replace(part, out)
    return out


def state():
    """למסך ולשיחה: מה מוגדר עכשיו."""
    B = own()
    return {"v": hashlib.sha1(json.dumps(B, sort_keys=True).encode()).hexdigest()[:8] if B else "0", "css": css(), "colors": COLORS,
            "logos": {k: {"own": bool(file(k)) or (k == "anim" and bool((B.get("anim") or {}).get("off"))), "name": (B.get(k) or {}).get("name", "") if file(k) else ""} for k in MAIN},
            "anim": not no_anim(), **{k: get(k) for k in DEFAULT}, "changed": sorted(B)}


def tell():
    """אותו דבר, במילים."""
    B, out = own(), []
    for k, he in MAIN.items():
        out.append("%s: %s" % (he, "הוחלף (%s)" % B[k]["name"] if file(k) else "ללא" if k == "anim" and no_anim() else "המקורי"))
    out += ["צבע ההדגשה: %s%s" % (get("hi"), "" if "hi" in B else " (המקורי)"), "רקע הכתובית: %s%s" % (get("box"), "" if "box" in B else " (המקורי)"),
            "לוגו בפינה: %s" % ("בלי" if not get("corner") else {"auto": "בצד הפנוי", "right": "תמיד בימין", "left": "תמיד בשמאל"}[get("side")]),
            "כיסוי ראש לכל הגברים בתמונות: %s" % ("כן" if get("hats") else "לא"),
            "האשטגים קבועים: %s" % " ".join(get("tags")), "שורה קבועה בסוף התיאור: %s" % (get("ending") or "אין")]
    return out
