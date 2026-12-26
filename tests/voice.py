# -*- coding: utf-8 -*-
"""A made-up Hebrew talk for the tests. No recording of any person is kept in this repository.

    apt-get install mbrola mbrola-hb2
    python3 tests/voice.py out.wav [seconds]

The words are written once in Hebrew and once by sound. The talk holds what a raw clip holds: a pause, a hesitation and a
sentence that was started twice."""
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

VOICE = "/usr/share/mbrola/hb2/hb2"
# (Hebrew, by sound, silence after it). ' = the stressed vowel follows; without it the last one is stressed
TALK = [
    ("שלום לכולם, היום נדבר על פרשת השבוע.", "Sal'om lekul'am , haj'om nedab'eR al paRaS'at haSav'ua", 0.7),
    ("פרעה חולם חלום, ואף אחד לא יודע לפתור אותו.", "paR'o Xol'em Xal'om , ve'af eX'ad lo jod'ea lift'oR ot'o", 0.9),
    ("אה", "e:", 1.1),
    ("יוסף יוצא מהבור", "jos'ef jots'e mehab'oR", 1.6),
    ("יוסף יוצא מהבור ועומד לפני המלך.", "jos'ef jots'e mehab'oR ve?om'ed lifn'ei ham'eleX", 0.5),
    ("הוא לא אומר אני יודע, הוא אומר אלוקים יענה.", "hu lo om'eR an'i jod'ea , hu om'eR elok'im ja?an'e", 0.8),
    ("וזה מלמד אותנו דבר גדול.", "vez'e melam'ed ot'anu dav'aR gad'ol", 0.6),
    ("גם כשקשה לנו, יש בתוכנו אור קטן שמחכה להידלק.", "gam kSekaS'e l'anu , jeS betoX'enu ?oR kat'an SemeXak'e lehidal'ek", 0.7),
    ("כל אדם יכול להאיר את הבית שלו, ואת הרחוב, ואת העיר.", "kol ad'am jaX'ol leha?'iR et hab'ait Sel'o , ve'et haReX'ov , ve'et ha?'iR", 0.9),
    ("אברהם אבינו פתח את האוהל לכל אורח.", "avRah'am av'inu pat'aX et ha?'ohel leX'ol oR'eaX", 0.6),
    ("הוא נתן לו מים, ולחם, ומקום לנוח.", "hu nat'an lo m'aim , vel'eXem , umak'om lan'uaX", 0.8),
    ("אז השבוע, תדליקו נר אחד, ותראו כמה אור הוא מוסיף.", "az haSav'ua , tadl'iku neR eX'ad , vetiR'u k'ama ?oR hu mos'if", 0.7),
    ("תכתבו לי בתגובות מה אתם לוקחים מהפרשה.", "tiXtev'u li batguv'ot ma at'em lokX'im mehapaRaS'a", 0.5),
    ("שבת שלום, ולהתראות בשבוע הבא.", "Sab'at Sal'om , velehitRa?'ot baSav'ua hab'a", 0.6),
]
SOUNDS = re.compile(r"tS|dZ|Ts|ts|[aeiou]:?|[?bgdhvzXtjklmnspRSZNwf']")
LONG = {"S": 105, "s": 100, "X": 95, "Ts": 125, "f": 95, "h": 55, "?": 45, "R": 60, "l": 60, "v": 60, "j": 60, "d": 60, "b": 65, "g": 65}


def phones(text):
    """[(sound, stressed)] with None between words."""
    out = []
    for word in text.split():
        if word == ",":
            out.append(",")
            continue
        s = SOUNDS.findall(word)
        marked, seq, hit = "'" in s, [], False
        for x in s:
            if x == "'":
                hit = True
                continue
            seq.append([{"ts": "Ts"}.get(x, x), hit and x[0] in "aeiou"])
            hit = hit and x[0] not in "aeiou"
        if not marked:
            v = [q for q in seq if q[0][0] in "aeiou"]
            if v:
                v[-1][1] = True
        out += [*map(tuple, seq), None]
    return out


def pho(text, base=205.0):
    """One sentence in the format of mbrola: sound, milliseconds, and (percent, pitch) points."""
    P = phones(text)
    real = [p for p in P if p and p != ","]
    rows, k = ["_ 60"], 0
    for i, p in enumerate(P):
        if p is None:
            continue
        if p == ",":
            rows.append("_ 190")
            continue
        k += 1
        s, strong = p
        if s.endswith(":"):
            rows.append("%s 620 10 %d 90 %d" % (s[0], base * 0.86, base * 0.82))
            continue
        near_end = i + 2 >= len(P) or P[i + 1] is None and P[i + 2:i + 3] == [","]
        f = base * (1.10 - 0.24 * k / len(real))
        if s in "aeiou":
            ms = (128 if strong else 78) * (1.45 if near_end else 1)
            rows.append("%s %d 20 %d 60 %d" % (s, ms, f, f * (1.12 if strong else 1.0)))
        else:
            rows.append("%s %d" % (s, LONG.get(s, 75)))
    return "\n".join(rows + ["_ 60", "#"]) + "\n"


def say(text, d):
    a, b = Path(d) / "x.pho", Path(d) / "x.wav"
    a.write_text(pho(text))
    subprocess.run(["mbrola", "-e", VOICE, str(a), str(b)], check=True, capture_output=True)
    with wave.open(str(b)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768, w.getframerate()


def talk(seconds=None, sr=48000, noise=0.0012, seed=7):
    """(samples at sr, [(hebrew, from, to)]). With seconds the talk repeats until it is long enough."""
    rng, parts, rows, t = np.random.default_rng(seed), [np.zeros(int(0.8 * sr), np.float32)], [], 0.8
    with tempfile.TemporaryDirectory() as d:
        cache = {}
        while True:
            for he, sound, rest in TALK:
                if sound not in cache:
                    x, r = say(sound, d)
                    n = int(len(x) * sr / r)
                    cache[sound] = np.interp(np.arange(n) * r / sr, np.arange(len(x)), x).astype(np.float32)
                x = cache[sound]
                parts += [x, np.zeros(int(rest * sr), np.float32)]
                rows.append((he, round(t, 2), round(t + len(x) / sr, 2)))
                t += len(x) / sr + rest
            if not seconds or t >= seconds:
                break
    x = np.concatenate(parts)
    if seconds:
        x = x[: int(seconds * sr)]
        rows = [r for r in rows if r[2] < seconds]
    x = x / np.abs(x).max() * 0.35
    hum = np.convolve(rng.normal(size=len(x) + 8), np.ones(9) / 9, "valid").astype(np.float32)          # a quiet room
    return x + hum * noise * 3, rows


def write(path, x, sr=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    x, rows = talk(float(sys.argv[2]) if len(sys.argv) > 2 else None)
    write(sys.argv[1], x)
    for he, a, b in rows:
        print("%6.2f %6.2f  %s" % (a, b, he))
