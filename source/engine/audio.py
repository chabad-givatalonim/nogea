# -*- coding: utf-8 -*-
"""הקול של הסרטון הסופי: חיבור הקטעים בלי קליקים, השוואת עוצמה בין המשפטים, ועוצמה אחידה לכל הרשתות."""
import json
import re
import subprocess

import numpy as np

from common import FFMPEG, FPS, NO_WINDOW, ToolError
from media import read_wav, write_wav

SR = 48000
SPF = SR // FPS


def level_curve(voice, islands, sr=SR):
    """עוצמה אחידה בין משפטים חזקים לחלשים: הגברה עדינה לכל קטע דיבור, שמשתנה רק בזמן השקט שביניהם."""
    hop = sr // 100
    n = len(voice) // hop
    if not n or not islands:
        return None
    p = (voice[: n * hop].reshape(n, hop) ** 2).mean(1)
    lv = []
    for s, e, *_ in islands:
        seg = p[int(s * 100): max(int(s * 100) + 1, int(e * 100))]
        seg = seg[seg > np.percentile(seg, 95) * 0.01] if len(seg) else seg
        lv.append(10 * np.log10(seg.mean() + 1e-10) if len(seg) else -90.0)
    lv = np.array(lv)
    dur = np.array([e - s for s, e, *_ in islands])
    good = lv > lv.max() - 25
    if good.sum() < 2:
        return None
    order = np.argsort(lv[good])
    cum = np.cumsum(dur[good][order])
    target = lv[good][order][np.searchsorted(cum, cum[-1] / 2)]
    gain = np.where(good, np.clip((target - lv) * 0.75, -5, 7), 0.0)
    # קטעים קצרים מאוד נצמדים לשכניהם, כדי שמילה בודדת לא תקפוץ
    for k in range(len(gain)):
        if dur[k] < 0.5 and len(gain) > 1:
            nb = [gain[q] for q in (k - 1, k + 1) if 0 <= q < len(gain)]
            gain[k] = 0.35 * gain[k] + 0.65 * float(np.mean(nb))
    t, g = [], []
    for (s, e, *_), v in zip(islands, gain):
        t += [s, e]
        g += [v, v]
    curve = np.interp(np.arange(n) / 100 + 0.005, t, g)
    return np.interp(np.arange(len(voice)) / hop, np.arange(n) + 0.5, 10 ** (curve / 20)).astype(np.float32)


def assemble(voice, segs):
    """מחבר את הקטעים שנשארו; דהייה של 8 מילישניות בכל חיבור מונעת קליקים, ו-40 בסוף הסרטון."""
    out = []
    f = int(SR * 0.008)
    up = np.linspace(0, 1, f, dtype=np.float32)
    for a, b in segs:
        x = voice[a * SPF: b * SPF].copy()
        x = np.pad(x, (0, (b - a) * SPF - len(x)))
        if len(x) > 2 * f:
            x[:f] *= up
            x[-f:] *= up[::-1]
        out.append(x)
    if out and len(out[-1]) > 6 * f:
        out[-1][-5 * f:] *= np.linspace(1, 0, 5 * f, dtype=np.float32)
    return np.concatenate(out) if out else np.zeros(0, np.float32)


CHAIN = ("highpass=f=75,equalizer=f=220:t=q:w=1.1:g=-1.5,equalizer=f=3600:t=q:w=1.0:g=1.8,"
         "acompressor=threshold=-22dB:ratio=2.4:attack=9:release=170:knee=5,deesser=i=0.12")


def _ff(args):
    p = subprocess.run([str(FFMPEG), "-hide_banner", "-nostdin", "-y"] + [str(a) for a in args], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    err = p.stderr.decode("utf-8", "replace")
    if p.returncode:
        raise ToolError("audio: " + err[-800:])
    return err


def measure(path):
    err = _ff(["-i", path, "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    s = err[err.rfind("Summary:"):]
    get = lambda k: float(re.search(k + r":\s*(-?[\d.]+|-inf)", s).group(1).replace("-inf", "-99"))
    return {"lufs": get("I"), "lra": get("LRA"), "peak": get("Peak")}


def finish(src, dst, target=-14.0, peak=-1.5, bed=None):
    """עיבוד קול ועוצמה סופית. מודדים, מתקנים, ומודדים שוב.
    bed = (קובץ המנגינה, הגברה): נבנתה מראש ביחס לדיבור, ולכן רק עוצמת הדיבור משתנה כאן, ושתיהן עוברות יחד את הגבלת השיאים."""
    tmp = str(dst) + ".tmp.wav"
    _ff(["-v", "error", "-i", src, "-af", CHAIN, "-ar", SR, "-c:a", "pcm_f32le", tmp])
    m = measure(tmp)
    if m["lufs"] < -60:
        _ff(["-v", "error", "-i", src, "-c:a", "pcm_s16le", dst])
        return m
    gain = target - m["lufs"]
    res = None
    # הגבלת שיאים בדגימת-יתר פי 4: שומרת גם על השיאים שבין הדגימות
    top = "aresample=%d,alimiter=limit=%.4f:attack=4:release=60:level=false,aresample=%d" % (SR * 4, 10 ** ((peak - 0.3) / 20), SR)
    for _ in range(4):
        if bed:
            how = ["-i", bed[0], "-filter_complex", "[0:a]volume=%.2fdB,aformat=channel_layouts=stereo[v];[1:a]volume=%.4f[m];[v][m]amix=inputs=2:duration=first:normalize=0,%s" % (gain, bed[1], top)]
        else:
            how = ["-af", "volume=%.2fdB,%s" % (gain, top)]
        _ff(["-v", "error", "-i", tmp] + how + ["-c:a", "pcm_s16le", dst])
        res = measure(dst)
        if abs(res["lufs"] - target) <= 0.35:
            break
        gain += target - res["lufs"]
    try:
        import os
        os.unlink(tmp)
    except OSError:
        pass
    return res


def build(work, segs, islands, dst, target=-14.0, bed=None):
    """מהקול הנקי של הצילום לקול הסופי של הסרטון הערוך. bed = מנגינה מתחת לדיבור (music.py)."""
    voice, sr = read_wav(work / "voice_clean.wav")
    if sr != SR:
        raise ToolError("bad sample rate")
    c = level_curve(voice, islands)
    if c is not None:
        voice = voice * c
    pk = float(np.abs(voice).max()) if len(voice) else 0
    if pk > 0.98:
        voice = voice * (0.98 / pk)
    raw = str(dst) + ".raw.wav"
    write_wav(raw, assemble(voice, segs), SR)
    try:
        return finish(raw, dst, target, bed=bed)
    finally:
        try:
            import os
            os.unlink(raw)
        except OSError:
            pass


if __name__ == "__main__":
    import sys
    print(json.dumps(measure(sys.argv[1])))
