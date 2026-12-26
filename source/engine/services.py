# -*- coding: utf-8 -*-
"""השירותים החינמיים שיוצרים תמונות וקטעים. כל אחד מהם יכול להיות עמוס, להשתנות או להיסגר – ולכן אף אחד מהם הוא לא תנאי לסרטון.

חשבון  – Cloudflare Workers AI. חשבון חינם בלי כרטיס אשראי, מכסה יומית מתחדשת. מצייר, בודק את התמונות, ובוחר רגעים.
מתנדבים – AI Horde. בלי חשבון ובלי מכסה, אבל מחכים בתור (כחצי שעה).
הדגמות – Hugging Face Spaces. בלי חשבון, שלוש הפעלות ביום בערך. מהן מגיעים קטעי הווידאו."""
import base64
import contextlib
import ctypes
import json
import math
import os
import re
import threading
import time
import uuid

import net
from common import SHARED, log, read_json, write_json

KEY, USE = SHARED / "picture_key.json", SHARED / "picture_use.json"
SIZES = ((1024, 1824), (864, 1536), (768, 1344))
TILE = 26.05                    # כמה עולה כל ריבוע של 512 נקודות, מעוגל כלפי מעלה: עדיף לספור יותר ולא פחות
_lock = threading.RLock()


class Stop(Exception):
    """השירות לא נתן תשובה. why: key – המפתח לא מתאים; quota – המכסה להיום נגמרה; busy – עמוס כרגע; bad – הבקשה עצמה נדחתה; gone – ההזמנה פגה; away – המודל כבר לא מוצע שם."""

    def __init__(self, why, text="", until=0.0):
        super().__init__("%s %s" % (why, text))
        self.why, self.text, self.until = why, text, until


# ---------- מונה יומי ----------
def _today():
    return time.strftime("%Y-%m-%d", time.gmtime())           # המכסות מתחדשות לפי שעון גריניץ'


def used():
    u = read_json(USE, {}) or {}
    return u if u.get("day") == _today() else {"day": _today(), "rest": {k: v for k, v in (u.get("rest") or {}).items() if v > time.time()}}


@contextlib.contextmanager
def _hold():
    """החלון ועריכה מצ'אט כותבים את אותו מונה: קריאה וכתיבה יחד, ורק אחד מהם בכל רגע."""
    f, h, end = USE.with_suffix(".lock"), None, time.time() + 4
    with _lock:
        while h is None and time.time() < end:
            try:
                h = os.open(f, os.O_CREAT | os.O_EXCL)
            except OSError:
                try:
                    if time.time() - f.stat().st_mtime > 20:       # נשאר מתוכנה שנסגרה באמצע
                        f.unlink()
                except OSError:
                    pass
                time.sleep(0.02)
        try:
            yield
        finally:
            if h is not None:
                os.close(h)
                with contextlib.suppress(OSError):
                    f.unlink()


def note_use(**kw):
    with _hold():
        u = used()
        for k, v in kw.items():
            if k == "rest":
                u.setdefault("rest", {}).update(v)
            else:
                u[k] = u.get(k, 0) + v
        write_json(USE, u)


def resting(name):
    """עד מתי השירות הזה לא זמין (0 = זמין)."""
    t = (used().get("rest") or {}).get(name, 0)
    return t if t > time.time() else 0


# ---------- המפתח של החשבון ----------
class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _seal(data, lock=True):
    """הצפנה של Windows: רק המשתמש הזה, במחשב הזה, יכול לפתוח."""
    buf = ctypes.create_string_buffer(data, len(data))
    a, b = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    f = ctypes.windll.crypt32.CryptProtectData if lock else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(a), None, None, None, None, 1, ctypes.byref(b)):
        raise OSError("crypt")
    try:
        return ctypes.string_at(b.p, b.n)
    finally:
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree(b.p)


_key = [None, False]
trouble = {"key": False, "busy": 0}        # המפתח נדחה בפעם האחרונה שניסינו; כמה פעמים ברצף המצייר לא ענה


def key():
    """(מספר חשבון, מפתח) או None. מחוץ ל-Windows (עריכה מצ'אט) המשתמש שם אותם במשתני הסביבה, ולא בקובץ."""
    env = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if all(env):
        return env
    with _lock:
        if not _key[1]:
            r = read_json(KEY, None)
            try:
                _key[0] = tuple(json.loads(_seal(base64.b64decode(r["sealed"]), False))) if r else None
            except (OSError, ValueError, KeyError):
                _key[0] = None
            _key[1] = True
        return _key[0]


def save_key(account, token):
    with _lock:
        write_json(KEY, {"sealed": base64.b64encode(_seal(json.dumps([account, token]).encode())).decode()})
        _key[:] = [(account, token), True]
        trouble.update(key=False, busy=0)
        with _hold():
            u = used()
            for k in ("cloud", "painter"):
                (u.get("rest") or {}).pop(k, None)
            write_json(USE, u)


def forget_key():
    with _lock:
        KEY.unlink(missing_ok=True)
        KEY.with_suffix(".json.bak").unlink(missing_ok=True)
        _key[:] = [None, True]


def tell_apart(*texts):
    """המשתמש מדביק שני קודים, אולי הפוך או עם רווחים: מספר החשבון הוא 32 ספרות ואותיות a-f, והמפתח ארוך יותר."""
    parts = re.findall(r"[A-Za-z0-9_\-]{20,}", " ".join(texts))
    acc = next((x for x in parts if re.fullmatch(r"[0-9a-f]{32}", x)), None)
    tok = next((x for x in sorted(parts, key=len, reverse=True) if x != acc and len(x) >= 35), None)
    return acc, tok


# ---------- החשבון ----------
PAINTER, BRAIN, EYES = "@cf/black-forest-labs/flux-2-klein-4b", "@cf/google/gemma-4-26b-a4b-it", "@cf/cloudflare/clef-2"
LIMIT = 9400                    # מתוך 10,000 ביום. עוצרים קצת לפני


def _cloud(model, body, ctype="application/json", timeout=100, who=None, cost=0.0):
    acc, tok = who or key() or (None, None)
    if not acc:
        raise Stop("key")
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    text = ""
    for i in range(3):
        try:
            code, b = net.fetch("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (acc, model), body, {"Authorization": "Bearer " + tok, "Content-Type": ctype}, timeout)
        except net.Offline as e:
            if e.sent:
                note_use(neurons=cost)               # התשובה אבדה בדרך, אבל ייתכן שהעבודה נעשתה ונספרה אצלם
            if i == 2:
                raise
            time.sleep(2 + 3 * i)
            continue
        j = net.as_json(b)
        if code == 200 and j.get("success", True) and j:
            return j.get("result", j)
        errs = j.get("errors") or []
        nums, text = {e.get("code") for e in errs if isinstance(e, dict)}, "%s %s" % (code, "; ".join(str(e.get("message")) for e in errs if isinstance(e, dict))[:300])
        if nums & {3036, 4006} or (code == 429 and "neuron" in text.lower()):
            raise Stop("quota", text, (int(time.time() // 86400) + 1) * 86400 + 60)
        if code in (404, 410) and not nums & {7003} or nums & {5007, 5028, 5035}:
            raise Stop("away", text, time.time() + 6 * 3600)
        if code == 401 or code == 403 and errs or nums & {7003, 10000, 9109}:       # 403 בלי הסבר הוא חסימה של הרשת, לא מפתח שגוי
            raise Stop("key", text)
        if code == 400:
            raise Stop("bad", text)
        time.sleep(3 + 5 * i)
    raise Stop("busy", text, time.time() + 240)


def try_key(acc, tok):
    """בדיקה אמיתית של החשבון, בבקשה הכי קטנה שיש."""
    _cloud(BRAIN, {"messages": [{"role": "user", "content": "Reply with the word yes."}], "max_completion_tokens": 16}, timeout=40, who=(acc, tok))


def _ready():
    if not key():
        raise Stop("key")
    t = resting("cloud")
    if t:
        raise Stop("quota", until=t)
    if used().get("neurons", 0) > LIMIT:
        t = (int(time.time() // 86400) + 1) * 86400 + 60
        note_use(rest={"cloud": t})                 # מכאן והלאה כולם יודעים שהחשבון נח, ולא מנסים שוב
        raise Stop("quota", until=t)


def _spend(fn):
    try:
        r = fn()
        trouble["key"] = False
        return r
    except Stop as e:
        if e.why == "quota":
            note_use(rest={"cloud": e.until})
        elif e.why == "key":                        # אולי תקלה זמנית אצלם: שעה בלי החשבון, ואז מנסים שוב
            trouble["key"] = True
            note_use(rest={"cloud": time.time() + 3600})
        raise


def paint(prompt, seed):
    """תמונה אחת מהחשבון. מחזיר את תוכן הקובץ."""
    _ready()
    err = None
    for w, h in SIZES:
        cost = TILE * math.ceil(w / 512) * math.ceil(h / 512)
        body, ctype = net.form({"prompt": prompt[:2000], "width": w, "height": h, "seed": int(seed) % 2 ** 31})
        try:
            r = _spend(lambda: _cloud(PAINTER, body, ctype, cost=cost))
        except Stop as e:
            err = e
            if e.why == "bad":                      # אולי המידות לא מתאימות לשירות: מנסים קטן יותר
                continue
            trouble["busy"] += e.why == "busy"
            if e.why == "away" or trouble["busy"] >= 2:       # המצייר לא זמין: בינתיים מציירים המתנדבים, והבודק של החשבון ממשיך
                trouble["busy"] = 0
                note_use(rest={"painter": max(e.until, time.time() + 1800)})
            raise
        trouble["busy"] = 0
        note_use(neurons=cost)
        im = r.get("image") if isinstance(r, dict) else None
        if not im:
            raise Stop("bad", "no image")
        return base64.b64decode(im.split(",")[-1])
    raise err


def _text(r):
    """התשובה הכתובה, בכל אחד מהמבנים שהשירות מחזיר."""
    if isinstance(r, str):
        return r
    if isinstance(r, dict):
        if isinstance(r.get("response"), str):
            return r["response"]
        if isinstance(r.get("response"), (dict, list)):
            return json.dumps(r["response"], ensure_ascii=False)
        for c in r.get("choices") or []:
            t = (c.get("message") or {}).get("content") or c.get("text")
            if isinstance(t, list):
                t = "".join(x.get("text", "") for x in t if isinstance(x, dict))
            if t:
                return t
    return ""


def find_json(text):
    """מוציא את ה-JSON מתוך תשובה, גם אם יש סביבו מילים."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    dec = json.JSONDecoder()
    for m in re.finditer(r"[\[{]", text):
        try:
            return dec.raw_decode(text[m.start():])[0]
        except ValueError:
            continue
    return None


def think(system, user, images=(), most=2500):
    """שאלה למודל השפה של החשבון, עם תמונות או בלי. מחזיר טקסט."""
    _ready()
    content = [{"type": "text", "text": user}] + [{"type": "image_url", "image_url": {"url": data_url(b)}} for b in images] if images else user
    for more in (1, 4):                              # המודל לפעמים "חושב בקול" ונגמר לו המקום: פעם שנייה עם יותר מקום
        r = _spend(lambda: _cloud(BRAIN, {"messages": [{"role": "system", "content": system}, {"role": "user", "content": content}], "max_completion_tokens": most * more, "temperature": 0.4,
                                          "chat_template_kwargs": {"enable_thinking": False}}, timeout=150, cost=(len(user) / 2 + 700 * len(images)) * 0.0091 + 14))
        u = r.get("usage") or {} if isinstance(r, dict) else {}
        note_use(neurons=(u.get("prompt_tokens") or len(user) / 2 + 700 * len(images)) * 0.0091 + (u.get("completion_tokens") or 500) * 0.0273)
        t = _text(r)
        if t.strip():
            return t
    raise Stop("bad", "empty answer")


def data_url(b):
    kind = "png" if b[:4] == b"\x89PNG" else "webp" if b[8:12] == b"WEBP" else "jpeg"
    return "data:image/%s;base64,%s" % (kind, base64.b64encode(b).decode())


def look(images, questions, about=""):
    """שאלות כן/לא על תמונות. questions = {מזהה: שאלה}. מחזיר {מזהה: הסתברות ל"כן"}."""
    _ready()
    r = _spend(lambda: _cloud(EYES, {"model": "clef-2", "state": about or "A picture that will appear in a short video.", "images": [data_url(b) for b in images],
                                     "questions": {k: {"type": "noul", "instructions": q} for k, q in questions.items()}}, cost=35.0 * max(1, len(images))))
    note_use(neurons=35.0 * max(1, len(images)))
    a = r.get("answers") or {} if isinstance(r, dict) else {}
    out = {k: float(v["noul"]) for k, v in a.items() if isinstance(v, dict) and "noul" in v}
    if set(out) != set(questions):
        raise Stop("bad", "answers")
    return out


# ---------- המתנדבים ----------
CROWD = "https://aihorde.net/api/v2/"
CROWD_HEAD = {"apikey": "0000000000", "Client-Agent": "video-helper:1.0:anonymous", "Content-Type": "application/json"}
# לפי סדר העדפה. ההגדרות נבדקו: עם יותר צעדים השירות מסרב למי שאין לו חשבון
CROWD_MODELS = [("Z-Image-Turbo", dict(sampler_name="k_euler", scheduler="simple", cfg_scale=1.0, steps=9)),
                ("Krea2-Turbo_fp8", dict(sampler_name="k_euler", scheduler="simple", cfg_scale=1.0, steps=8)),
                ("AlbedoBase XL (SDXL)", dict(sampler_name="k_dpmpp_2m", karras=True, cfg_scale=6.0, steps=28))]
CROWD_LIFE = 1140                   # הזמנה שלא הגיע תורה תוך 20 דקות נמחקת אצלם
_pace, _eta = [0.0], {"t": 0.0, "s": {}}


def _crowd(path, data=None, method=None):
    with _lock:                                      # לא יותר משתי פניות בשנייה
        wait = _pace[0] + 0.75 - time.time()
        if wait > 0:
            time.sleep(wait)
        _pace[0] = time.time()
    code, b = net.fetch(CROWD + path, json.dumps(data).encode() if data is not None else None, CROWD_HEAD, 40, method=method)
    return code, net.as_json(b)


def crowd_eta(i):
    """כמה שניות ממתינים עכשיו למצייר הזה, לפי מה שהשירות מפרסם. None = לא ידוע; אין מי שמריץ אותו = המון."""
    return _eta["s"].get(CROWD_MODELS[i % len(CROWD_MODELS)][0], 9e9) if _eta["s"] else None


def _crowd_order(first):
    """סדר הפנייה למציירים: הטוב ביותר מבין אלה שיספיקו לפני שההזמנה נמחקת, ואחריהם לפי זמן ההמתנה."""
    if time.time() - _eta["t"] > 180:
        code, b = net.fetch(CROWD + "status/models?type=image&model_state=all", None, CROWD_HEAD, 30)
        rows = net.as_json(b) if code == 200 else []
        _eta.update(t=time.time(), s={m["name"]: m.get("eta") or 0 for m in rows if isinstance(m, dict) and m.get("count")} if isinstance(rows, list) else {})
    n = len(CROWD_MODELS)
    order = [(first + k) % n for k in range(n)]
    return sorted(order, key=lambda i: 0 if crowd_eta(i) < CROWD_LIFE * 0.8 else crowd_eta(i)) if _eta["s"] else order


def crowd_ask(prompt, seed, first=0):
    """מזמין תמונה מהמתנדבים. מחזיר (מספר הזמנה, מודל)."""
    if resting("crowd"):
        raise Stop("busy", until=resting("crowd"))
    text = ""
    for i in _crowd_order(first):
        name, par = CROWD_MODELS[i]
        for _ in range(3):
            code, j = _crowd("generate/async", {"prompt": prompt[:1800], "params": dict(par, width=768, height=1344, n=1, seed=str(int(seed) % 2 ** 31)), "nsfw": False, "censor_nsfw": True, "trusted_workers": False,
                                                "slow_workers": True, "models": [name], "r2": True, "shared": False, "replacement_filter": True})
            if j.get("id"):
                return j["id"], i
            text = str(j.get("message"))[:200]
            if code != 429:
                break
            time.sleep(1.5)
    note_use(rest={"crowd": time.time() + 900})
    raise Stop("busy", text, time.time() + 900)


def crowd_look(rid):
    """(תוכן התמונה או None, שניות שנשארו בערך)."""
    code, j = _crowd("generate/check/" + rid)
    if code == 404:
        raise Stop("gone", "expired")                # המחשב היה כבוי או ישן, וההזמנה נמחקה אצלם: מזמינים שוב
    if j.get("faulted") or j.get("is_possible") is False:
        raise Stop("gone", "nobody")                 # אין כרגע מי שמריץ את המצייר הזה: עוברים לבא
    if code != 200 or not j.get("done"):
        return None, j.get("wait_time") or 0
    code, j = _crowd("generate/status/" + rid)
    g = (j.get("generations") or [None])[0]
    if not g or g.get("censored") or not g.get("img"):
        raise Stop("bad", "empty")
    code, b = net.fetch(g["img"], timeout=60) if g["img"].startswith("https://") else (200, base64.b64decode(g["img"]))
    if code != 200 or len(b) < 5000:
        raise Stop("bad", "download %s" % code)
    return b, 0


def crowd_drop(rid):
    try:
        _crowd("generate/status/" + rid, method="DELETE")
    except net.Offline:
        pass


# ---------- ההדגמות ----------
# (כתובת, פעולה, מה שולחים). שדה שלא מופיע כאן מקבל את ערך ברירת המחדל שהשירות עצמו מפרסם
CLIPS = [("zerogpu-aoti-wan2-2-fp8da-aoti-faster", "generate_video", {"steps": 4, "duration_seconds": 4.0, "guidance_scale": 1, "guidance_scale_2": 1, "randomize_seed": True}),
         ("r3gm-wan2-2-fp8da-aoti-preview", "generate_video", {"steps": 4, "duration_seconds": 4.0, "guidance_scale": 1, "guidance_scale_2": 1, "randomize_seed": True, "frame_multiplier": "64", "quality": 8}),
         ("lightricks-ltx-2-3", "generate_video", {"duration": 4.0, "enhance_prompt": False, "randomize_seed": True, "height": 1344, "width": 768})]
STILLS = [("mcp-tools-z-image-turbo", "generate", {"resolution": "1152x2048", "steps": 8, "shift": 3.0, "random_seed": True})]
_spaces = {}


def _space(host):
    """מה השירות יודע לקבל, כפי שהוא מפרסם בעצמו."""
    c = _spaces.get(host)
    if c and time.time() - c["t"] < 3600:
        return c
    base = "https://%s.hf.space" % host
    code, b = net.fetch(base + "/config", timeout=30)
    j = net.as_json(b)
    if code != 200 or "dependencies" not in j:
        raise Stop("busy", "%s %s" % (host, code), time.time() + 3600)
    base += j.get("api_prefix") or ""
    code, b = net.fetch(base + "/info", timeout=30)
    c = _spaces[host] = {"t": time.time(), "base": base, "fn": {d.get("api_name"): d.get("id") for d in j["dependencies"]}, "api": net.as_json(b).get("named_endpoints") or {}}
    return c


def _fill(params, values):
    """מסדר את הערכים לפי מה שהשירות מבקש. בשדה עם רשימת אפשרויות נבחרת זו שמתחילה בערך שלנו."""
    out = []
    for p in params:
        n, v = p.get("parameter_name"), None
        if n in values:
            v = values[n]
            kinds = (p.get("type") or {}).get("enum") or re.findall(r"'([^']*)'", (p.get("python_type") or {}).get("type", "")) if isinstance(v, str) and len(v) < 60 else []
            hit = next((k for k in kinds if str(k).startswith(v)), None)
            v = hit if hit is not None else v if not kinds else p.get("parameter_default")
        elif p.get("parameter_has_default"):
            v = p.get("parameter_default")
        out.append(v)
    return out


def _urls(x):
    if isinstance(x, dict):
        if x.get("url"):
            yield x["url"]
        else:
            for v in x.values():
                yield from _urls(v)
    elif isinstance(x, list):
        for v in x:
            yield from _urls(v)


def _wait_time(text):
    """כמה שניות עד שהמכסה מתחדשת, מתוך הודעת השירות ("Try again in 3:20:10")."""
    m = re.search(r"in\s+(?:(\d+)\s*days?,?\s*)?(\d{1,2}):(\d\d):(\d\d)", text)
    return (int(m.group(1) or 0) * 86400 + int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4)) + 60) if m else 6 * 3600


def _run_space(host, api, values, wait=240):
    c = _space(host)
    ep = c["api"].get("/" + api)
    if not ep or api not in c["fn"]:
        raise Stop("busy", host + " changed", time.time() + 86400)
    s = uuid.uuid4().hex[:12]
    code, b = net.fetch(c["base"] + "/queue/join?", json.dumps({"data": _fill(ep["parameters"], values), "fn_index": c["fn"][api], "session_hash": s, "event_data": None, "trigger_id": None}).encode(),
                        {"Content-Type": "application/json"}, 40)
    if code != 200:
        raise Stop("busy", "%s join %s" % (host, code), time.time() + 1800)
    t0 = time.time()
    for line in net.lines(c["base"] + "/queue/data?session_hash=" + s, wait):
        if line.startswith("data:"):
            m = net.as_json(line[5:].encode())
            if m.get("msg") == "process_completed":
                o = m.get("output") or {}
                if m.get("success") and not o.get("error"):
                    u = next(_urls(o.get("data")), None)
                    if not u:
                        raise Stop("bad", host + " no file")
                    code, b = net.fetch(u, timeout=90)
                    if code != 200 or len(b) < 5000:
                        raise Stop("busy", "%s file %s" % (host, code), time.time() + 1800)
                    return b
                text = str(o.get("error") or m.get("title") or "")[:300]
                if "quota" in text.lower() or "exceeded" in text.lower():
                    raise Stop("quota", text, time.time() + _wait_time(text))
                raise Stop("busy", "%s %s" % (host, text), time.time() + 3600)
            if m.get("msg") == "close_stream":
                break
        if time.time() - t0 > wait:
            break
    raise Stop("busy", host + " no answer", time.time() + 1800)


def _any_space(rows, values, wait):
    """מנסה את ההדגמות לפי הסדר. המכסה משותפת לכולן, ולכן כשהיא נגמרת לא ממשיכים לבאה."""
    if resting("spaces"):
        raise Stop("quota", until=resting("spaces"))
    last = Stop("busy", "none", min(resting(r[0]) or time.time() + 60 for r in rows))
    for host, api, fixed in rows:
        if resting(host):
            continue
        try:
            b = _run_space(host, api, dict(fixed, **(values(host) if callable(values) else values)), wait)
            note_use(spaces=1)
            return b, host
        except Stop as e:
            last = e
            log("pictures:", host, e)
            if e.why == "quota":
                note_use(rest={"spaces": e.until})
                raise
            if e.until:
                note_use(rest={host: e.until})
        except net.Offline as e:
            last = e
            note_use(rest={host: time.time() + 180})
    raise last


def _upload(host, jpg):
    c = _space(host)
    body, ctype = net.form({}, [("files", "in.jpg", "image/jpeg", jpg)])
    code, b = net.fetch(c["base"] + "/upload", body, {"Content-Type": ctype}, 60)
    j = net.as_json(b)
    if code != 200 or not isinstance(j, list) or not j:
        raise Stop("busy", "%s upload %s" % (host, code), time.time() + 1800)
    return {"path": j[0], "orig_name": "in.jpg", "meta": {"_type": "gradio.FileData"}}


def space_still(prompt):
    return _any_space(STILLS, {"prompt": prompt}, 120)[0]


def space_clip(jpg, motion, seconds=4.0):
    """קטע קצר שמתחיל בתמונה הזאת, באורך של הרגע עצמו (קטע ארוך יותר עולה יותר מהמכסה). מחזיר (תוכן הקובץ, מאיפה)."""
    s = round(seconds, 1)
    return _any_space(CLIPS, lambda host: {"input_image": _upload(host, jpg), "prompt": motion, "duration_seconds": s, "duration": s}, 280)


# ---------- תרגום ----------
def english(text):
    """תיאור שהמשתמש כתב בעברית, באנגלית – השפה שהשירותים מבינים היטב."""
    if not re.search("[א-ת]", text or ""):
        return text
    if key() and not resting("cloud"):
        try:
            t = think("You translate a short Hebrew description of a picture into one fluent English description for an image generator. Keep every visual detail, add nothing. Answer with the translation only.", text, most=300)
            if t and not re.search("[א-ת]", t):
                return t.strip().strip('"')
        except (Stop, net.Offline) as e:
            log("translate:", e)
    from urllib.parse import urlencode
    code, b = net.fetch("https://api.mymemory.translated.net/get", urlencode({"q": text[:450], "langpair": "he|en"}).encode(), {"Content-Type": "application/x-www-form-urlencoded"}, 25)
    t = ((net.as_json(b).get("responseData") or {}).get("translatedText") or "") if code == 200 else ""
    if not t or re.search("[א-ת]", t) or "MYMEMORY" in t.upper():
        raise Stop("busy", "translate %s" % code, time.time() + 900)
    return t
