# -*- coding: utf-8 -*-
"""A made-up phone clip, like the ones people pick: H.264 High 1920x1080 turned by 90 degrees, about 17 Mbps, a slightly uneven frame rate, AAC, and
the table of contents at the end of the file. Every frame carries its number as black and white squares, and a flash comes together with a beep.

    python3 tests/clip.py out.mov [--fps 30] [--seconds 10] [--voice talk.wav] [--face face.jpg]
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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--voice")
    p.add_argument("--face")
    p.add_argument("--rate", default="17M")
    a = p.parse_args()
    n = int(a.seconds * a.fps)
    y, x = np.mgrid[0:h, 0:w]
    base = np.stack([60 + 50 * y / h + 12 * np.sin(x / 23), 70 + 40 * x / w + 12 * np.sin(y / 17), 90 + 50 * (1 - y / h)], 2)
    base = np.clip(base + np.random.default_rng(3).normal(0, 5, (h, w, 1)), 0, 255).astype(np.uint8)
    if a.face:
        from PIL import Image
        im = Image.open(a.face).convert("RGB")
        k = max(w / im.width, h / im.height)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        face = np.asarray(im)[:h, (im.width - w) // 2:(im.width - w) // 2 + w]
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
