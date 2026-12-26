# -*- coding: utf-8 -*-
"""תהליך זיהוי פנים (MTCNN, משקולות מחבילת facenet-pytorch, רישיון MIT).
שימוש: w_faces.py <video> <out.json> <samples_per_second | count:N>
לכל דגימה: מיקום הפנים, העיניים, האף והפה (יחסי לגודל התמונה) + מדדי חדות ועיניים פקוחות לבחירת תמונת השער."""
import math
import subprocess
import sys

import numpy as np

from common import FFMPEG, NO_WINDOW, cv2, write_json
from faces_np import WEIGHTS, nms, square
from media import _matrix, probe

try:
    import torch
    import torch.nn.functional as F
    torch.set_num_threads(6)
except ImportError:
    torch = None


class Net:
    def __init__(self):
        z = np.load(WEIGHTS)
        self.w = {k: torch.from_numpy(z[k].astype(np.float32)) for k in z.files}

    def conv(self, net, name, act, x):
        x = F.conv2d(x, self.w["%s.%s.weight" % (net, name)], self.w["%s.%s.bias" % (net, name)])
        return F.prelu(x, self.w["%s.%s.weight" % (net, act)]) if act else x

    def lin(self, net, name, act, x):
        x = F.linear(x, self.w["%s.%s.weight" % (net, name)], self.w["%s.%s.bias" % (net, name)])
        return F.prelu(x, self.w["%s.%s.weight" % (net, act)]) if act else x

    def pnet(self, x):
        x = F.max_pool2d(self.conv("p", "conv1", "prelu1", x), 2, 2, ceil_mode=True)
        x = self.conv("p", "conv3", "prelu3", self.conv("p", "conv2", "prelu2", x))
        return self.conv("p", "conv4_2", None, x), F.softmax(self.conv("p", "conv4_1", None, x), 1)

    def rnet(self, x):
        x = F.max_pool2d(self.conv("r", "conv1", "prelu1", x), 3, 2, ceil_mode=True)
        x = F.max_pool2d(self.conv("r", "conv2", "prelu2", x), 3, 2, ceil_mode=True)
        x = self.conv("r", "conv3", "prelu3", x).permute(0, 3, 2, 1).reshape(x.shape[0], -1)
        x = self.lin("r", "dense4", "prelu4", x)
        return self.lin("r", "dense5_2", None, x), F.softmax(self.lin("r", "dense5_1", None, x), 1)

    def onet(self, x):
        x = F.max_pool2d(self.conv("o", "conv1", "prelu1", x), 3, 2, ceil_mode=True)
        x = F.max_pool2d(self.conv("o", "conv2", "prelu2", x), 3, 2, ceil_mode=True)
        x = F.max_pool2d(self.conv("o", "conv3", "prelu3", x), 2, 2, ceil_mode=True)
        x = self.conv("o", "conv4", "prelu4", x).permute(0, 3, 2, 1).reshape(x.shape[0], -1)
        x = self.lin("o", "dense5", "prelu5", x)
        return (self.lin("o", "dense6_2", None, x), self.lin("o", "dense6_3", None, x),
                F.softmax(self.lin("o", "dense6_1", None, x), 1))


def crops(img, b, size):
    H, W = img.shape[2:]
    out, ok = [], []
    for k, (x0, y0, x1, y1) in enumerate(b.astype(int)):
        x0, y0, x1, y1 = max(0, x0 - 1), max(0, y0 - 1), min(W, x1), min(H, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        out.append(F.interpolate(img[:, :, y0:y1, x0:x1], (size, size), mode="area"))
        ok.append(k)
    return (torch.cat(out) if out else None), ok


def find(net, rgb, minsize=48, th=(0.6, 0.7, 0.75)):
    img = torch.from_numpy(rgb.astype(np.float32)).permute(2, 0, 1)[None]
    img = (img - 127.5) * 0.0078125
    H, W = rgb.shape[:2]
    sc, B, S, R = 12.0 / minsize, [], [], []
    while min(H, W) * sc >= 12:
        reg, prob = net.pnet(F.interpolate(img, (int(H * sc + 1), int(W * sc + 1)), mode="area"))
        p, reg = prob[0, 1].numpy(), reg[0].numpy()
        ys, xs = np.where(p >= th[0])
        if len(ys):
            b = np.stack([np.floor((2 * xs + 1) / sc), np.floor((2 * ys + 1) / sc), np.floor((2 * xs + 12) / sc), np.floor((2 * ys + 12) / sc)], 1)
            s = p[ys, xs]
            k = nms(b, s, 0.5)
            B.append(b[k]); S.append(s[k]); R.append(reg[:, ys, xs].T[k])
        sc *= 0.709
    if not B:
        return []
    b, s, r = np.concatenate(B), np.concatenate(S), np.concatenate(R)
    k = nms(b, s, 0.7)
    b, r = b[k], r[k]
    w, h = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
    b = square(np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1))
    x, ok = crops(img, b, 24)
    if x is None:
        return []
    b = b[ok]
    r, p = net.rnet(x)
    s, r = p[:, 1].numpy(), r.numpy()
    m = s > th[1]
    b, s, r = b[m], s[m], r[m]
    if not len(b):
        return []
    k = nms(b, s, 0.7)
    b, r = b[k], r[k]
    w, h = b[:, 2] - b[:, 0] + 1, b[:, 3] - b[:, 1] + 1
    b = square(np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1))
    x, ok = crops(img, b, 48)
    if x is None:
        return []
    b = b[ok]
    r, pt, p = net.onet(x)
    s, r, pt = p[:, 1].numpy(), r.numpy(), pt.numpy()
    m = s > th[2]
    b, s, r, pt = b[m], s[m], r[m], pt[m]
    if not len(b):
        return []
    w, h = b[:, 2] - b[:, 0] + 1, b[:, 3] - b[:, 1] + 1
    pts = np.stack([w[:, None] * pt[:, :5] + b[:, :1] - 1, h[:, None] * pt[:, 5:10] + b[:, 1:2] - 1], 2)
    b = np.stack([b[:, 0] + r[:, 0] * w, b[:, 1] + r[:, 1] * h, b[:, 2] + r[:, 2] * w, b[:, 3] + r[:, 3] * h], 1)
    k = nms(b, s, 0.7, "Min")
    return [(b[i], float(s[i]), pts[i]) for i in k]


def detect(net, rgb):
    with torch.inference_mode():
        return find(net, rgb)


if torch is None:
    from faces_np import Net, detect  # noqa: E402,F811


def features(gray, box, pts):
    """חדות הפנים, ניגודיות באזור העיניים (עין עצומה = ניגודיות נמוכה) ופתיחת הפה."""
    H, W = gray.shape
    x0, y0, x1, y1 = [int(v) for v in box]
    face = gray[max(0, y0):min(H, y1), max(0, x0):min(W, x1)]
    if face.size < 400:
        return 0.0, 0.0, 0.0
    sharp = float(cv2.Laplacian(cv2.resize(face, (160, 200)), cv2.CV_32F).var())
    d = max(8.0, float(np.hypot(*(pts[1] - pts[0]))))
    eye = []
    for p in pts[:2]:
        ex, ey = p
        q = gray[int(max(0, ey - 0.16 * d)):int(ey + 0.16 * d) + 1, int(max(0, ex - 0.24 * d)):int(ex + 0.24 * d) + 1].astype(np.float32)
        if q.size > 30:
            row = q.min(1)                      # כמה שורות מכילות אישון כהה
            eye.append(float((row < q.mean() - 0.9 * q.std()).mean()) + 0.004 * float(q.std()))
    mx, my = (pts[3] + pts[4]) / 2
    q = gray[int(max(0, my - 0.1 * d)):int(my + 0.28 * d) + 1, int(max(0, mx - 0.22 * d)):int(mx + 0.22 * d) + 1].astype(np.float32)
    mouth = float(np.percentile(q, 50) - np.percentile(q, 5)) if q.size > 30 else 0.0
    return sharp, (min(eye) if len(eye) == 2 else 0.0), mouth


def main():
    video, out, rate = sys.argv[1], sys.argv[2], sys.argv[3]
    info = probe(video)
    dur = max(0.1, info["duration"])
    fps = max(0.2, int(rate[6:]) / dur) if rate.startswith("count:") else float(rate)
    # גודל עבודה: צד קצר 540
    w, h = info["width"], info["height"]
    k = 540.0 / min(w, h)
    w, h = int(round(w * k / 2) * 2), int(round(h * k / 2) * 2)
    p = subprocess.Popen([str(FFMPEG), "-v", "error", "-nostdin", "-i", str(video), "-an", "-vf",
                          "fps=%.4f,scale=%d:%d:in_color_matrix=%s" % (fps, w, h, _matrix(info)), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, creationflags=NO_WINDOW)
    net, res, i = Net(), [], 0
    while True:
        raw = p.stdout.read(w * h * 3)
        if len(raw) < w * h * 3:
            break
        rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        t = round((i + 0.5) / fps, 3)
        i += 1
        s = 360.0 / min(w, h)
        small = cv2.resize(rgb, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        faces = detect(net, small)
        if not faces:
            res.append({"t": t})
            continue
        # הדובר = הפנים הגדולות ביותר, עם העדפה למרכז
        b, sc, pts = max(faces, key=lambda f: (f[0][2] - f[0][0]) * (1 - 0.4 * abs((f[0][0] + f[0][2]) / 2 / (w * s) - 0.5)))
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        sharp, eye, mouth = features(gray, b / s, pts / s)
        e = float(np.hypot(*(pts[1] - pts[0]))) or 1.0
        turn = float(abs((pts[2][0] - (pts[0][0] + pts[1][0]) / 2) / e))
        roll = float(math.degrees(math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])))
        res.append({"t": t, "s": round(sc, 3), "box": [round(float(b[0] / s / w), 4), round(float(b[1] / s / h), 4),
                                                     round(float((b[2] - b[0]) / s / w), 4), round(float((b[3] - b[1]) / s / h), 4)],
                    "pts": [[round(float(q[0] / s / w), 4), round(float(q[1] / s / h), 4)] for q in pts],
                    "sharp": round(sharp, 1), "eye": round(eye, 3), "mouth": round(mouth, 1), "turn": round(turn, 3), "roll": round(roll, 1)})
        if i % 20 == 0:
            print("P faces %.3f" % min(1, t / dur), flush=True)
    p.wait()
    write_json(out, {"fps": fps, "w": w, "h": h, "samples": res})
    print("P done 1", flush=True)


if __name__ == "__main__":
    main()
