# -*- coding: utf-8 -*-
"""תמונת השער: בחירת פריים טוב של הדובר (עיניים פקוחות, חד, מבט למצלמה) ומשפט הפתיחה."""
import numpy as np

import media
from common import FPS, cv2


def candidates(faces, segs, env=None, n=8, side=None):
    """זמנים (בצילום) של פריימים מתאימים לשער, מהטוב ביותר, מפוזרים לאורך הסרטון. side = הפינה של הלוגו."""
    S = [s for s in (faces or {}).get("samples", []) if s.get("box") and s.get("s", 0) >= 0.9]
    if not S:
        a, b = segs[0] if segs else (0, 30)
        return [round((a + b) / 2 / FPS, 3)]
    m = np.median([s["box"] for s in S], 0)

    def inside(t):
        return any(a <= t * FPS <= b for a, b in segs)
    S = [s for s in S if inside(s["t"]) and abs(s["box"][0] - m[0]) < 0.2 and abs(s["box"][1] - m[1]) < 0.14 and s["box"][2] > 0.6 * m[2]] or S
    f = {k: np.array([s[k] for s in S], float) for k in ("sharp", "eye", "mouth", "turn")}
    roll = np.array([abs(s["roll"]) for s in S])

    def z(v):
        return np.clip((v - np.median(v)) / (np.percentile(v, 80) - np.percentile(v, 20) + 1e-6), -1.5, 1.5)
    score = 1.0 * z(f["eye"]) + 0.6 * z(np.log(f["sharp"] + 1)) - 0.9 * z(f["turn"]) - 0.35 * z(roll) - 0.25 * z(f["mouth"])
    # היד לא מסתירה את הפנים: זיהוי פנים בטוח יותר
    score += 1.2 * z(np.array([s["s"] for s in S]))
    if side:                                                  # קצה הכובע לא נכנס מתחת ללוגו שבפינה
        x, y, w = (np.array([s["box"][k] for s in S], float) for k in range(3))
        edge = (x + w / 2 if side == "right" else 1 - x - w / 2) + w
        score -= 2.5 * np.clip((edge - 0.79) / 0.04, 0, 1) * (np.abs(y - 0.24) < 0.14)
    order, out = np.argsort(-score), []
    for i in order:
        t = S[i]["t"]
        if all(abs(t - q) > 1.2 for q in out):
            out.append(t)
        if len(out) >= n:
            break
    return [round(float(t), 3) for t in out]


def eyes_open(gray, pts):
    """מדד עין פקוחה: כמה מגובה העין כהה (אישון) לעומת קו דק של עין עצומה."""
    d = max(8.0, float(np.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])))
    v = []
    for x, y in pts[:2]:
        q = gray[int(max(0, y - 0.13 * d)):int(y + 0.13 * d) + 1, int(max(0, x - 0.11 * d)):int(x + 0.11 * d) + 1].astype(np.float32)
        if q.size < 20:
            return 0.0
        v.append(float(q.max(1).mean() - q.mean(1).min()) / (q.mean() + 1))
    return min(v)


def frame(master, t):
    """הפריים ברזולוציה מלאה, אחרי חידוד עדין ותאורה מאוזנת."""
    fr = media.sample_frames(master, [t], 1080)
    if not fr:
        fr = media.sample_frames(master, [max(0, t - 0.3)], 1080)
    im = fr[0][1].copy()
    soft = cv2.GaussianBlur(im, (0, 0), 1.6)
    im = cv2.addWeighted(im, 1.35, soft, -0.35, 0)
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.addWeighted(cv2.createCLAHE(1.4, (6, 6)).apply(lab[..., 0]), 0.45, lab[..., 0], 0.55, 0)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def jpeg(im, q=93):
    return cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


def logo_side(faces, segs=None):
    """הפינה הפנויה יותר: הצד הרחוק מהראש."""
    S = [s for s in (faces or {}).get("samples", []) if s.get("box")]
    if segs:
        S = [s for s in S if any(a <= s["t"] * FPS <= b for a, b in segs)] or S
    if not S:
        return "right"
    c = float(np.median([s["box"][0] + s["box"][2] / 2 for s in S]))
    return "right" if c <= 0.5 else "left"
