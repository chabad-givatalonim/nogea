# -*- coding: utf-8 -*-
"""ציור כתוביות, לוגואים ושער לתמונות, בעזרת הדפדפן שכבר מותקן ב-Windows (Edge או Chrome), בלי חלון."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np

import brand
from common import FONTS, LIGHT, LOGOS, NO_WINDOW, VIDEO_EXT, WEB, ToolError, adopt, browser_paths, cv2, log

try:
    import websocket
except ImportError:          # בלי הספרייה שמדברת עם הדפדפן מציירים ישירות (paint.py)
    websocket = None

# הלוגו המונפש של המשתמש: הרגע שבו האצבע נוגעת בלב, וקטע קצר אחריו שבו התמונה כפולה בקובץ עצמו – מדלגים עליו.
ANIM = {"972bdf6ac9fbec4856a76b7d49905609": {"touch": 2.35, "skip": [2.5, 3.13]}}


def logo_file(kind):
    """הלוגו שהמשתמש בחר ב"לוגו ופרטים", ואם לא החליף – מהתיקייה שלו. anim = הלוגו המונפש (קובץ וידאו),
    disc = הלוגו הראשי בעיגול של הסיום, chabad_cover = הלוגו השני על השער."""
    new = brand.file(kind)
    if new or kind == "anim" and brand.no_anim():
        return new
    kind = {"disc": "nogea", "chabad_cover": "chabad"}.get(kind, kind)
    if kind == "anim":
        clips = [p for p in sorted(LOGOS.glob("*")) if p.suffix.lower() in VIDEO_EXT and not p.name.startswith(".")]
        return ([p for p in clips if "נוגע" in p.name or "nogea" in p.name.lower()] or clips or [None])[0]
    files = [p for p in sorted(LOGOS.glob("*")) if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and not p.name.startswith(".")]
    chabad = [p for p in files if any(w in p.name.lower().replace('"', "").replace("״", "").replace("'", "") for w in ("חבד", "גבעת", "chabad"))]
    nogea = [p for p in files if p not in chabad and ("נוגע" in p.name or "nogea" in p.name.lower())] or [p for p in files if p not in chabad and p.stem == "image"]
    if not chabad and nogea and len(files) == 2:           # הלוגו השני קיבל שם אחר
        chabad = [p for p in files if p != nogea[0]]
    if kind == "chabad":
        return chabad[0] if chabad else None
    return (nogea or [p for p in files if p not in chabad] or [None])[0]


def anim_info():
    """זמני הלוגו המונפש. קובץ אחר שהמשתמש ישים מוצג כמו שהוא, מההתחלה ובלי דילוג."""
    p = logo_file("anim")
    if not p:
        return None
    s = p.stat()
    key = (str(p), s.st_size, s.st_mtime_ns)
    if _anim.get("key") != key:
        _anim.update(key=key, info=ANIM.get(hashlib.md5(p.read_bytes()).hexdigest()) or {"touch": 0, "skip": [1e6, 1e6]})
    return dict(_anim["info"], file=p)


_anim = {}


def sweep():
    """שאריות זמניות שלנו מפעם שבה המחשב כבה באמצע."""
    for d in Path(tempfile.gettempdir()).glob("nogea_stage_*"):
        try:
            if time.time() - d.stat().st_mtime > 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def data_uri(path_or_bytes, mime="image/png"):
    b = path_or_bytes if isinstance(path_or_bytes, bytes) else Path(path_or_bytes).read_bytes()
    return "data:%s;base64,%s" % (mime, base64.b64encode(b).decode("ascii"))


def Stage():
    """מי שמצייר: הדפדפן של Windows, ואם אין או שהוא לא נפתח – ציור ישיר באותו מראה."""
    if websocket and not LIGHT and browser_paths():
        try:
            return Browser()
        except ToolError as e:
            log("painting without a browser:", e)
    import paint
    return paint.Painter(logo_file, brand.look())


class Browser:
    def __init__(self):
        self.proc = self.ws = None
        self.n = 0
        self.dir = tempfile.mkdtemp(prefix="nogea_stage_")
        errors = []
        for exe in browser_paths():
            try:
                self._start(exe)
                self._load()
                return
            except Exception as e:  # noqa: BLE001 – מנסים את הדפדפן הבא
                errors.append("%s: %s" % (Path(exe).name, e))
                self._stop()
        shutil.rmtree(self.dir, ignore_errors=True)
        raise ToolError("לא הצלחתי להפעיל את Edge או Chrome לציור הכתוביות. " + " | ".join(errors))

    def _start(self, exe):
        prof = Path(self.dir) / Path(exe).stem
        self.proc = subprocess.Popen(
            [exe, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=%s" % prof, "--no-first-run", "--no-default-browser-check",
             "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--force-color-profile=srgb", "--disable-extensions",
             "--disable-background-networking", "--disable-sync", "--disable-component-update", "--mute-audio", "--window-size=1080,1920"] +
            ([] if os.name == "nt" else ["--no-sandbox", "--disable-dev-shm-usage"]) + ["about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        adopt(self.proc)
        port_file = prof / "DevToolsActivePort"
        t0 = time.time()
        while not port_file.exists() or not port_file.read_text().strip():
            if time.time() - t0 > 40:
                raise ToolError("browser did not start")
            time.sleep(0.1)
        port = int(port_file.read_text().split("\n")[0])
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        page = None
        while page is None:
            tabs = json.load(opener.open("http://127.0.0.1:%d/json" % port, timeout=10))
            page = next((t for t in tabs if t.get("type") == "page"), None)
            if page is None:
                if time.time() - t0 > 40:
                    raise ToolError("no page")
                time.sleep(0.1)
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60, suppress_origin=True)

    def cmd(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise ToolError("%s: %s" % (method, m["error"].get("message")))
                return m.get("result", {})

    def js(self, expr):
        r = self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if r.get("exceptionDetails"):
            raise ToolError("js: " + json.dumps(r["exceptionDetails"], ensure_ascii=False)[:600])
        return r.get("result", {}).get("value")

    def _load(self):
        css = (WEB / "stage.css").read_text(encoding="utf-8")
        css = re.sub(r'url\("/fonts/([^"]+)"\)', lambda m: 'url("%s")' % data_uri(FONTS / m.group(1), "font/ttf"), css)
        js = (WEB / "stage.js").read_text(encoding="utf-8")
        own = ";".join("%s:%s" % x for x in brand.css().items())
        html = ('<!doctype html><html lang="he" style="%s"><meta charset="utf-8"><style>html,body{margin:0;background:transparent}%s</style>'
                '<body><div class="stage" id="s"></div><script>%s</script></body></html>' % (own, css, js))
        frame = self.cmd("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self.cmd("Page.enable")
        self.cmd("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
        self.cmd("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
        self.cmd("Page.setDocumentContent", frameId=frame, html=html)
        ok = self.js('Promise.all(["700 80px Rubik","800 80px Rubik","900 80px Rubik"].map(f=>document.fonts.load(f,"אבג"))).then(r=>r.every(x=>x.length>0))')
        if not ok:
            raise ToolError("font did not load")

    def shot(self, x=0, y=0, w=1080, h=1920):
        r = self.cmd("Page.captureScreenshot", format="png", clip={"x": x, "y": y, "width": w, "height": h, "scale": 1}, captureBeyondViewport=True)
        return base64.b64decode(r["data"])

    def _images(self):
        self.js("Promise.all([...document.images].map(i=>i.decode().catch(()=>0))).then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))")

    def caption(self, words, y=None):
        """מחזיר (תמונת RGBA כ-PNG, x, y) של כתובית אחת."""
        self.js('(()=>{const s=document.getElementById("s");s.innerHTML=\'<div class="cap-box"></div>\';const b=s.firstChild;%s Stage.caption(b,%s)})()'
                % ('b.style.top="%dpx";' % y if y else "", json.dumps(words, ensure_ascii=False)))
        r = self.js('(()=>{const r=document.querySelector(".cap").getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]})()')
        x0, y0 = int(r[0]) - 12, int(r[1]) - 12
        x1, y1 = int(r[2]) + 14, int(r[3]) + 14
        return self.shot(x0, y0, x1 - x0, y1 - y0), x0, y0

    def corner(self, side):
        self.js('document.getElementById("s").innerHTML=Stage.corner(%s,%s)' % (json.dumps(side), json.dumps(data_uri(logo_file("nogea")))))
        self._images()
        r = self.js('(()=>{const r=document.querySelector(".corner").getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]})()')
        x0, y0 = int(r[0]) - 30, int(r[1]) - 26
        return self.shot(x0, y0, int(r[2]) + 30 - x0, int(r[3]) + 36 - y0), x0, y0

    def _piece(self, html, sel, pad=(30, 26, 30, 40)):
        self.js('document.getElementById("s").innerHTML=%s' % html)
        self._images()
        r = self.js('(()=>{const r=document.querySelector("%s").getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]})()' % sel)
        x0, y0 = int(r[0]) - pad[0], int(r[1]) - pad[1]
        return (self.shot(x0, y0, int(r[2]) + pad[2] - x0, int(r[3]) + pad[3] - y0), x0, y0), [int(round(v)) for v in r]

    def closing(self, side, still=False):
        """הסיום, יחד עם המילים האחרונות: סמל חב"ד במקום הלוגו הקטן שבפינה, והעיגול שבו רץ הלוגו המונפש (ריק, עם הצל) והמקום שלו.
        still = העיגול עם הלוגו הרגיל בתוכו, כשאין לוגו מונפש."""
        card = self._piece("Stage.endcard(%s,%s)" % (json.dumps(side), json.dumps(data_uri(logo_file("chabad")))), ".endcard")[0]
        pic = json.dumps(data_uri(logo_file("disc"))) if still or not logo_file("anim") else '""'
        disc, box = self._piece("Stage.endlogo(%s)" % pic, ".endlogo")
        return card, disc, box

    def cover(self, photo_jpg, words, side, pos="50% 0", scale=None, origin=None):
        d = {"photo": data_uri(photo_jpg, "image/jpeg"), "words": words, "side": side, "pos": pos, "scale": scale, "origin": origin,
             "nogea": data_uri(logo_file("nogea")), "chabad": data_uri(logo_file("chabad_cover"))}
        self.js('Stage.cover(document.getElementById("s"),%s)' % json.dumps(d, ensure_ascii=False))
        # תמונת הרקע נטענת כרקע CSS – מחכים לפענוח שלה
        self.js('new Promise(r=>{const i=new Image();i.onload=i.onerror=()=>r(1);i.src=%s})' % json.dumps(d["photo"]))
        self._images()
        return self.shot()

    def _stop(self):
        if self.ws:
            try:
                self.cmd("Browser.close")
            except Exception:  # noqa: BLE001
                pass
            try:
                self.ws.close()
            except Exception:  # noqa: BLE001
                pass
            self.ws = None
        if self.proc:
            try:
                self.proc.wait(8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None

    def close(self):
        self._stop()
        for _ in range(10):
            shutil.rmtree(self.dir, ignore_errors=True)
            if not os.path.exists(self.dir):
                break
            time.sleep(0.3)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def decode_png(b):
    """PNG -> (צבע מוכפל בשקיפות, שקיפות) מוכן להלבשה על הווידאו."""
    im = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise ToolError("bad png")
    if im.shape[2] == 3:
        im = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
    a = im[..., 3:4].astype(np.float32) / 255.0
    return (im[..., :3].astype(np.float32) * a), a


if __name__ == "__main__":
    log("browsers:", browser_paths(), logo_file("nogea"), logo_file("chabad"))
