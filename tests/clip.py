# -*- coding: utf-8 -*-
"""A made-up phone clip, like the ones people pick: H.264 High 1920x1080 turned by 90 degrees, about 17 Mbps, a slightly uneven frame rate, AAC, and
the table of contents at the end of the file. Every frame carries its number as black and white squares, and a flash comes together with a beep.
With --face a drawn head, nobody's, stands in the middle: enough for the engine's face finder.

    python3 tests/clip.py out.mov [--fps 30] [--seconds 10] [--voice talk.wav] [--face]
"""
import argparse
import os
import subprocess
import wave

import numpy as np

w, h, BITS, SIDE = 540, 960, 11, 28          # drawn at half size
AT = [(100 + 32 * k, 500) for k in range(BITS)]
COLORS = {"red": (200, 40, 40), "green": (40, 170, 60), "blue": (40, 60, 200), "skin": (224, 172, 138), "gray": (128, 128, 128), "gold": (212, 175, 55)}
FLASH = (220, 560, 100, 60)


def number(im, n):
    """The squares, for whoever checks: im is a picture of 540x960"""
    for k, (x, y) in enumerate(AT):
        im[y:y + SIDE, x:x + SIDE] = 255 if n >> k & 1 else 0


def head(cx=265, cy=270, r=88):
    """A drawn person, 540x960"""
    from PIL import Image, ImageDraw, ImageFilter
    k = 2
    im = Image.new("RGB", (w * k, h * k), (150, 160, 172))
    cx, cy, r = cx * k, cy * k, r * k

    def oval(d, x, y, a, b, c):
        d.ellipse((cx + x * r - a * r, cy + y * r - b * r, cx + x * r + a * r, cy + y * r + b * r), fill=c)
    d, dark = ImageDraw.Draw(im), (190, 140, 112)
    d.rounded_rectangle((cx - 2.1 * r, cy + 1.75 * r, cx + 2.1 * r, h * k + 200), 90 * k, fill=(62, 78, 110))
    d.rectangle((cx - .42 * r, cy + .9 * r, cx + .42 * r, cy + 1.95 * r), fill=dark)
    oval(d, 0, -.28, 1.0, 1.12, (58, 42, 34))
    for x in (-.93, .93):
        oval(d, x, .05, .14, .26, dark)
    oval(d, 0, .08, .88, 1.16, (222, 176, 146))
    im, shade = im.filter(ImageFilter.GaussianBlur(1.5 * k)), Image.new("L", im.size, 0)
    for x, y, a, b, v in ((-.36, -.12, .27, .17, 90), (.36, -.12, .27, .17, 90), (0, .33, .17, .09, 110), (0, .92, .3, .1, 60), (-.8, .3, .2, .6, 60), (.8, .3, .2, .6, 60)):
        oval(ImageDraw.Draw(shade), x, y, a, b, v)
    im = Image.composite(Image.new("RGB", im.size, (120, 78, 60)), im, shade.filter(ImageFilter.GaussianBlur(7 * k)))
    d = ImageDraw.Draw(im)
    for q in (-1, 1):
        x = q * .36
        d.line([(cx + (x - .2) * r, cy - .36 * r), (cx + x * r, cy - .42 * r), (cx + (x + .2) * r, cy - .36 * r)], fill=(60, 42, 32), width=int(.075 * r), joint="curve")
        for dx, y, a, b, c in ((0, -.12, .175, .092, (245, 242, 238)), (0, -.12, .085, .09, (62, 44, 32)), (0, -.12, .04, .042, (12, 10, 10)), (.03, -.15, .018, .018, (255, 255, 255))):
            oval(d, x + dx, y, a, b, c)
        d.arc((cx + (x - .19) * r, cy - .235 * r, cx + (x + .19) * r, cy + .02 * r), 190, 350, fill=(66, 44, 36), width=int(.03 * r))
        oval(d, q * .075, .35, .035, .022, (110, 66, 52))
    d.ellipse((cx - .27 * r, cy + .54 * r, cx + .27 * r, cy + .74 * r), fill=(176, 88, 80))
    d.line([(cx - .26 * r, cy + .63 * r), (cx + .26 * r, cy + .63 * r)], fill=(110, 48, 46), width=int(.035 * r))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(.6 * k)).resize((w, h), Image.LANCZOS))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--voice")
    p.add_argument("--face", action="store_true")
    p.add_argument("--rate", default="17M")
    a = p.parse_args()
    n = int(a.seconds * a.fps)
    y, x = np.mgrid[0:h, 0:w]
    base = np.stack([60 + 50 * y / h + 12 * np.sin(x / 23), 70 + 40 * x / w + 12 * np.sin(y / 17), 90 + 50 * (1 - y / h)], 2)
    base = np.clip(base + np.random.default_rng(3).normal(0, 5, (h, w, 1)), 0, 255).astype(np.uint8)
    face = head() if a.face else None
    for k, c in enumerate(COLORS.values()):
        base[400:460, 100 + 56 * k:148 + 56 * k] = c
    wav = a.out + ".wav"
    if a.voice:
        with wave.open(a.voice) as f:
            sr, s = f.getframerate(), np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
        s = np.pad(s, (0, max(0, int(a.seconds * sr) - len(s))))[:int(a.seconds * sr)]
    else:
        sr = 48000
        t = np.arange(int(a.seconds * sr)) / sr
        s = 0.5 * np.sin(2 * np.pi * 1000 * t) * ((t % 1) < 0.1)
    with wave.open(wav, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((s * 32767).astype(np.int16).tobytes())
    tmp = a.out + ".tmp.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h), "-r", str(a.fps), "-i", "-", "-i", wav,
                            "-vf", "scale=1080:1920:flags=neighbor:out_color_matrix=bt709:out_range=tv,format=yuv420p,transpose=2,settb=1/90000,setpts='(N/%d+0.003*sin(N*1.7))/TB'" % a.fps, "-fps_mode", "passthrough",
                            "-enc_time_base", "1/90000", "-c:v", "libx264", "-preset", "ultrafast" if a.seconds > 20 else "veryfast", "-profile:v", "high", "-bf", "2", "-g", str(a.fps), "-b:v", a.rate, "-maxrate", a.rate, "-bufsize", a.rate,
                            "-x264-params", "nal-hrd=cbr:cabac=1:8x8dct=1", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                            "-video_track_timescale", "90000", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", tmp], stdin=subprocess.PIPE)
    fx, fy, fw, fh = FLASH
    for i in range(n):
        im = base.copy()
        if a.face:                                    # the head moves a little, and the picture lives
            dx, dy = int(4 * np.sin(i / a.fps * 1.3)), int(3 * np.sin(i / a.fps * 0.9))
            im = np.roll(face, (dy, dx), (0, 1)).copy()
        im[(i * 3) % h, :] = 255
        number(im, i)
        im[fy:fy + fh, fx:fx + fw] = 255 if i % a.fps < a.fps / 10 else 0
        enc.stdin.write(im.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation:v:0", "-90", "-i", tmp, "-c", "copy", a.out], check=True)
    os.remove(tmp); os.remove(wav)


if __name__ == "__main__":
    main()
