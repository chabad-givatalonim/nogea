# -*- coding: utf-8 -*-
"""פנייה לאינטרנט – רק לשירותי התמונות ולתיקיית הניגונים. נשלחים תיאור תמונה, תמונות שנוצרו ומספר של ניגון; הצילום, הקול והשם לא יוצאים מהמחשב."""
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
import uuid

AGENT = "Mozilla/5.0"


class Offline(Exception):
    """אין אינטרנט, או שהשירות לא עונה. sent = הבקשה יצאה, ורק התשובה אבדה."""

    def __init__(self, text="", sent=False):
        super().__init__(text)
        self.sent = sent


def _connect(address, timeout=30, source_address=None, **_):
    """מתחברים קודם בכתובת הרגילה (IPv4): ברשתות ביתיות הכתובות מהסוג החדש לפעמים לא עונות, ואז כל פנייה נתקעת דקה."""
    host, port = address[:2]
    err = None
    for fam, kind, proto, _, addr in sorted(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), key=lambda r: r[0] != socket.AF_INET)[:5]:
        s = socket.socket(fam, kind, proto)
        s.settimeout(6)
        try:
            s.connect(addr)
            s.settimeout(timeout)
            return s
        except OSError as e:
            err = e
            s.close()
    raise err or OSError("no address")


class _Https(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connect

    def connect(self):
        """ניתוק לפני שנשלח משהו: בטוח לנסות שוב."""
        for i in range(4):
            try:
                return super().connect()
            except ssl.SSLCertVerificationError:
                raise
            except OSError as e:
                if i == 3 or i and isinstance(e, socket.gaierror):          # הכתובת לא נמצאת גם בפעם השנייה: אין אינטרנט
                    raise
                time.sleep(0.7 * (i + 1))


class _Handler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req, context=self._context)


class _Redirect(urllib.request.HTTPRedirectHandler):
    """הפניה לכתובת אחרת: רק מוצפנת, ולעולם לא עם המפתח של החשבון."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://") or req.has_header("Authorization"):
            raise urllib.error.HTTPError(req.full_url, code, "redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_open = urllib.request.build_opener(_Handler, _Redirect)


def online(hosts=("aihorde.net", "huggingface.co", "api.cloudflare.com")):
    """האם יש אינטרנט בכלל, או שרק שירות אחד לא עונה? פותחים קשר ולא שולחים כלום."""
    for h in hosts:
        try:
            _connect((h, 443), 5).close()
            return True
        except OSError:
            continue
    return False


def fetch(url, data=None, headers=None, timeout=40, tries=None, method=None, limit=90_000_000):
    """(קוד, תוכן). קריאה חוזרת שלוש פעמים; שליחה (שעולה מכסה) חוזרת רק אם הקשר נותק מיד. קוד שגיאה של השירות מוחזר ולא נזרק."""
    if not url.startswith("https://"):
        raise ValueError("https only")
    tries, i, cuts = tries or (1 if data is not None else 3), 0, 0
    while True:
        t = time.time()
        try:
            with _open.open(urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, **(headers or {})}, method=method), timeout=timeout) as r:
                b = r.read(limit + 1)
                if len(b) > limit:
                    raise ValueError("too big")
                return r.status, b
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(200_000)
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            if isinstance(getattr(e, "reason", e), (ConnectionError, ssl.SSLEOFError)) and time.time() - t < 8 and cuts < 2:
                cuts += 1                  # הקשר נותק מיד, לפני שהשירות הספיק לעבוד. קורה ברשתות עם סינון, ובפעם השנייה עובר
                time.sleep(0.8 * cuts)
                continue
            i += 1
            if i >= tries:
                raise Offline(str(e), sent=not isinstance(e, urllib.error.URLError)) from e
            time.sleep(1.5 * i)


def stream(url, timeout=15, limit=90_000_000):
    """קובץ שמגיע חלק אחרי חלק: (הגודל הכולל או 0, חלק). אם הקשר נותק ממשיכים מאותו מקום."""
    if not url.startswith("https://"):
        raise ValueError("https only")
    total = got = bad = 0
    while True:
        try:
            with _open.open(urllib.request.Request(url, headers={"User-Agent": AGENT, **({"Range": "bytes=%d-" % got} if got else {})}), timeout=timeout) as r:
                total, skip = total or int(r.headers.get("Content-Length") or 0), got if r.status != 206 else 0
                while True:
                    b = r.read1(131072)
                    if not b:
                        break
                    if skip:                       # השרת התחיל מההתחלה: מדלגים על מה שכבר הגיע
                        skip, b = max(0, skip - len(b)), b[skip:]
                        if not b:
                            continue
                    got, bad = got + len(b), 0
                    if max(got, total) > limit:
                        raise ValueError("too big")
                    yield total, b
            if not total or got >= total:
                return
            raise OSError("cut")
        except urllib.error.HTTPError as e:
            with e:
                if got:
                    raise Offline(str(e)) from e
                yield 0, b"<html>%d" % e.code
            return
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            bad += 1
            if bad > 2:
                raise Offline(str(e)) from e
            time.sleep(0.6 * bad)


def lines(url, timeout=300, headers=None):
    """תשובה שמגיעה בזרם, שורה אחרי שורה."""
    try:
        with _open.open(urllib.request.Request(url, headers={"User-Agent": AGENT, **(headers or {})}), timeout=timeout) as r:
            for raw in r:
                yield raw.decode("utf-8", "replace").strip()
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        raise Offline(str(e)) from e


def as_json(b):
    try:
        return json.loads(b.decode("utf-8", "replace"))
    except ValueError:
        return {}


def form(fields, files=()):
    """טופס עם קבצים. files = [(שם השדה, שם הקובץ, סוג, תוכן)]. מחזיר (גוף, סוג התוכן)."""
    b, out = uuid.uuid4().hex, bytearray()
    for k, v in fields.items():
        out += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8")
    for k, name, ctype, data in files:
        out += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (b, k, name, ctype)).encode("utf-8") + data + b"\r\n"
    return bytes(out) + ("--%s--\r\n" % b).encode(), "multipart/form-data; boundary=" + b
