# -*- coding: utf-8 -*-
"""Is the finished video what the ordinary engine makes? The engine renders the same scene here, and every frame is compared.

    python3 tests/same.py <folder with out.mp4 and state.json, from page.mjs> <clip> [added files]
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import native

dir, src, *more = [Path(x).resolve() for x in sys.argv[1:]]
tmp = Path(tempfile.mkdtemp(dir=dir))
native.engine(tmp)
import brand  # noqa: E402
import compose  # noqa: E402
import media  # noqa: E402
import paint  # noqa: E402
import stage  # noqa: E402

t0 = time.time()
D = json.loads((dir / "state.json").read_text(encoding="utf-8"))
S, F = D["scene"], {f["file"]: f["name"] for f in D["files"].values()}
media.make_master([src], tmp, {str(src): D.get("cx", 0.5)})
P = paint.Painter(stage.logo_file, brand.look())
total = sum(b - a for a, b in S["segs"]) / 30


def shot(key):
    what, *a = json.loads(key)[1:]
    return P.closing(*a[:2])[a[2]] if what == "closing" else getattr(P, what)(*a)


layers = [compose.Layer(*shot(l["img"]), l["start"], l["end"], l["fi"], l["fo"]) for l in S["layers"]]
if S["anim"]:
    a = S["anim"]
    layers.append(compose.Anim(stage.anim_info(), shot(a["disc"]), a["box"], a["start"], total))
broll = [dict(b, file=next(p for p in more if p.stem == Path(F[Path(b["file"]).name]).stem)) for b in S["broll"]]
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", dir / "out.mp4", "-vn", "-c:a", "pcm_s16le", tmp / "v.wav"], check=True)
compose.render(tmp / "master.mp4", (1080, 1920), S["segs"], tmp / "v.wav", tmp / "out.mp4", plan=S["plan"], layers=layers, broll=broll)
print("  the engine took %.0f s" % (time.time() - t0))

w, h = 270, 480


def frames(path):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-an", "-vf", "scale=%d:%d:flags=area:in_color_matrix=bt709:out_range=pc,format=rgb24" % (w, h), "-fps_mode", "passthrough", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    while True:
        raw = p.stdout.read(w * h * 3)
        if len(raw) < w * h * 3:
            return
        yield np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32)


def soft(d):
    """The largest difference of a patch of 9 x 9 points: a single point says nothing after two encoders."""
    c = np.cumsum(np.cumsum(np.pad(d, ((1, 0), (1, 0))), 0), 1)
    return float((c[9:, 9:] - c[:-9, 9:] - c[9:, :-9] + c[:-9, :-9]).max() / 81)


rows = [(float(np.abs(a - b).mean()), soft(np.abs(a - b).mean(2))) for a, b in zip(frames(tmp / "out.mp4"), frames(dir / "out.mp4"))]
rows[0] = 0.0, 0.0                       # on the site the first frame is the cover: browser.mjs looks at it
mean, worst = np.array(rows).T
n = round(total * 30)


def part(name, at):
    if len(at):
        k = at[int(np.argmax(worst[at]))]
        print("  %-14s %4d frames  mean %.2f  worst patch %5.1f at %.2f s" % (name, len(at), mean[at].mean(), worst[k], k / 30))


t = np.arange(len(rows)) / 30
pics = {k: np.flatnonzero([any(b["kind"] == k and b["start"] <= x < b["end"] for b in S["broll"]) for x in t]) for k in ("image", "video")}
end = np.flatnonzero(t >= (S["anim"] or S["layers"][-1])["start"])
rest = np.setdiff1d(np.arange(len(rows)), np.concatenate([*pics.values(), end]))
for name, at in (("the speaker", rest), ("added picture", pics["image"]), ("added clip", pics["video"]), ("the ending", end)):
    part(name, at)
sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image  # noqa: E402
k = int(np.argmax(worst))
for name, p in (("engine", tmp / "out.mp4"), ("site", dir / "out.mp4")):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", p, "-vf", "select=eq(n\\,%d)" % k, "-frames:v", "1", dir / ("worst-%s.png" % name)], check=True)
A, B = (Image.open(dir / ("worst-%s.png" % x)).convert("RGB") for x in ("engine", "site"))
both = Image.new("RGB", (2160, 1920))
both.paste(A, (0, 0)), both.paste(B, (1080, 0))
both.save(dir / "worst.png")
(dir / "worst-engine.png").unlink(), (dir / "worst-site.png").unlink()
ok = len(rows) == n and mean.max() < 3 and worst.max() < 14
print("%s  the same picture as the engine's  %d frames of %d, %.0f s" % ("✓" if ok else "✗", len(rows), n, time.time() - t0))
sys.exit(not ok)
