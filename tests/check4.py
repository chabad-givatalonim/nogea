# -*- coding: utf-8 -*-
"""Checks the result of proof 4 with ordinary ffmpeg: check4.py <clip> <result> <scene> <what the browser knew about the clip>  ->  JSON"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import clip as made
import native

tmp = tempfile.mkdtemp()
native.engine(tmp)
import media  # noqa: E402

src, out, S, seen = sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), json.loads(sys.argv[4])
w, h = 1080, 1920


def frames(path, vf):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-an", "-vf", vf + ",scale=out_color_matrix=bt709:in_color_matrix=auto:out_range=pc,format=rgb24", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    while True:
        raw = p.stdout.read(w * h * 3)
        if len(raw) < w * h * 3:
            return
        yield np.frombuffer(raw, np.uint8).reshape(h, w, 3)


def place(x, y, z, fx, fy):
    """A point of the clip on the zoomed screen"""
    if z <= 1.0001:
        return x, y
    left, top = compose._corner(z, fx, fy)
    return (x / w - left) * z * w, (y / h - top) * z * h


def look(im, z=1, fx=0.5, fy=0.36):
    """(the number of the frame, is the flash on, the colours)"""
    def at(x, y, r):
        X, Y = place(2 * x, 2 * y, z, fx, fy)
        return im[int(Y) - r:int(Y) + r, int(X) - r:int(X) + r].reshape(-1, 3).mean(0)
    half = made.SIDE / 2
    num = sum((at(x + half, y + half, 8).mean() > 128) << k for k, (x, y) in enumerate(made.AT))
    fx_, fy_, fw, fh = made.FLASH
    return num, at(fx_ + fw / 2, fy_ + fh / 2, 20).mean() > 128, [at(124 + 56 * k, 430, 16) for k in range(len(made.COLORS))]


import compose  # noqa: E402

info = media.probe(src)
want = [look(im)[0] for im in frames(src, media.video_filter(info, (w, h)))]
got, flash, colors = [], [], []
plan = [p for (a, b), p in zip(S["segs"], S["plan"]) for _ in range(b - a)]
order = [f for a, b in S["segs"] for f in range(a, b)]
for im, p in zip(frames(out, "null"), plan):
    num, on, col = look(im, *p)
    got.append(num); flash.append(on); colors.append(col)
wrong = sum(g != want[f] for g, f in zip(got, order)) + abs(len(got) - len(order))
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vn", "-af", "aresample=48000:first_pts=0", "-ac", "1", "-f", "f32le", "-"], stdout=subprocess.PIPE, check=True).stdout
x = np.abs(np.frombuffer(raw, np.float32))
loud = np.convolve(x > 0.1, np.ones(48), "same") > 0
starts = [i / 30 for i in range(1, len(flash)) if flash[i] and not flash[i - 1] and order[i] == order[i - 1] + 1]
beeps = np.flatnonzero(loud[1:] & ~loud[:-1]) / 48000
sync = [round(1000 * float(min(beeps - t, key=abs)), 1) for t in starts]
q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", out], stdout=subprocess.PIPE, check=True).stdout)
v, a = (next(s for s in q["streams"] if s["codec_type"] == k) for k in ("video", "audio"))
head = Path(out).read_bytes()
target = np.array(list(made.COLORS.values()), float)
known = media._probe_light(src)                       # what ffmpeg itself says here, without ffprobe, as in the browser
json.dump({
    "probe": {k: [known[k], seen.get(k)] for k in known if k != "nb_frames" and known[k] != seen.get(k)},
    "size": "%dx%d" % (v["width"], v["height"]), "frames": len(got), "seconds": round(float(q["format"]["duration"]), 3), "video": v["codec_name"], "profile": v["profile"], "audio": "%s %s Hz" % (a["codec_name"], a["sample_rate"]),
    "mbps": round(float(q["format"]["bit_rate"]) / 1e6, 1), "fast": head.index(b"moov") < head.index(b"mdat"), "wrong": int(wrong), "sync": sync,
    "color": {k: round(float(v), 1) for k, v in zip(made.COLORS, np.abs(np.median(np.array(colors), 0) - target).max(1))}, "tags": "/".join(str(v.get(k)) for k in ("color_space", "color_primaries", "color_transfer", "color_range"))}, sys.stdout)
