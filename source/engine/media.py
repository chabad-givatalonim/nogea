# -*- coding: utf-8 -*-
"""בדיקת קבצים, הכנת עותק עבודה אחיד, הפרדת קול וניקוי רעש."""
import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from common import (DEEPFILTER, FFMPEG, FFPROBE, FPS, LIGHT, LOW_PRIORITY, NO_WINDOW, ToolError, ffmpeg_progress, log, run)


_seen = {}


def _probe_light(path):
    """אותם פרטים בלי ffprobe: ממה ש-ffmpeg עצמו כותב על הקובץ, וספירת הפריימים."""
    try:
        s = os.stat(path)
        key = (str(path), s.st_mtime_ns, s.st_size)
    except OSError as e:
        raise ToolError("הקובץ %s לא נמצא" % Path(path).name) from e
    if key not in _seen:
        _seen[key] = _probe_text(path)
    return dict(_seen[key])


def _probe_text(path):
    p = subprocess.run([str(FFMPEG), "-hide_banner", "-nostdin", "-i", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    s = p.stderr.decode("utf-8", "replace")
    if "Input #0" not in s:
        raise ToolError("הקובץ %s לא נפתח: %s" % (Path(path).name, s.strip()[-300:]))
    t = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s)
    info = {"duration": int(t.group(1)) * 3600 + int(t.group(2)) * 60 + float(t.group(3)) if t else 0.0, "has_audio": bool(re.search(r"Stream #0.*?: Audio:", s))}
    v = next((m for m in re.finditer(r"Stream #0[^\n]*?: Video: ([^\n]*)((?:\n(?!  Stream #)[^\n]*)*)", s) if "attached pic" not in m.group(1)), None)
    info["has_video"] = bool(v)
    if v:
        line, more = v.group(1), v.group(2)
        w, h = (int(q) for q in re.search(r"[ ,](\d{2,5})x(\d{2,5})", line).groups())
        r = re.search(r"rotation of (-?[\d.]+)", more) or re.search(r"rotate\s*:\s*(-?\d+)", more)
        rot = int(round(float(r.group(1)))) % 360 if r else 0
        if rot in (90, 270):
            w, h = h, w
        f = re.search(r"([\d.]+)(k?) fps", line) or re.search(r"([\d.]+)(k?) tbr", line)
        pix = re.search(r", ([a-z]+\d*[a-z0-9]*)(?:\(([^)]*)\))?, \d{2,5}x", line)
        col = [c.strip() for c in (pix.group(2) or "").split(",")] if pix else []
        tri = next((c.split("/") for c in col if "/" in c), None) or next(([c] * 3 for c in col if c.startswith("bt") or c.startswith("smpte")), [None] * 3)
        known = [None if c in (None, "unknown", "reserved") else c for c in tri]
        info.update(width=w, height=h, rotation=rot, fps=round(float(f.group(1)) * (1000 if f.group(2) else 1), 3) if f else 0.0, codec=line.split()[0].strip(","),
                    pix_fmt=pix.group(1) if pix else None, matrix=known[0], primaries=known[1], transfer=known[2], nb_frames=0)
        if Path(path).suffix.lower() in (".mp4", ".mov", ".m4v"):
            c = subprocess.run([str(FFMPEG), "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "null", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
            n = re.findall(rb"frame=\s*(\d+)", c.stderr)
            info["nb_frames"] = int(n[-1]) if n else 0
    return info


def probe(path):
    if not Path(FFPROBE).exists():
        return _probe_light(path)
    out = run([FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", path])
    j = json.loads(out.decode("utf-8", "replace"))
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = 0.0
    for d in ((j.get("format") or {}).get("duration"), (v or {}).get("duration"), (a or {}).get("duration")):
        try:
            dur = max(dur, float(d))
        except (TypeError, ValueError):
            pass
    info = {"duration": dur, "has_video": bool(v), "has_audio": bool(a)}
    if v:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        rot = 0
        for sd in v.get("side_data_list") or []:
            if "rotation" in sd:
                rot = int(round(float(sd["rotation"]))) % 360
        if not rot:
            try:
                rot = int((v.get("tags") or {}).get("rotate", 0)) % 360
            except ValueError:
                rot = 0
        if rot in (90, 270):
            w, h = h, w
        try:
            n, d = (v.get("avg_frame_rate") or "0/1").split("/")
            fps = float(n) / float(d) if float(d) else 0.0
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        info.update(width=w, height=h, rotation=rot, fps=round(fps, 3), codec=v.get("codec_name"),
                    pix_fmt=v.get("pix_fmt"), transfer=v.get("color_transfer"), matrix=v.get("color_space"),
                    primaries=v.get("color_primaries"), nb_frames=int(v.get("nb_frames") or 0))
    return info


def is_hdr(info):
    return info.get("transfer") in ("arib-std-b67", "smpte2084")


def _matrix(info):
    m = info.get("matrix")
    if m in ("smpte170m", "bt470bg", "bt601"):
        return "bt601"
    if m in ("bt2020nc", "bt2020c", "bt2020_ncl"):
        return "bt2020"
    if m == "bt709":
        return "bt709"
    return "bt709" if info.get("height", 0) >= 720 else "bt601"


def master_size(infos):
    """1080x1920; אם הצילום גדול יותר שומרים עודף כדי שתקריב לא יטשטש."""
    if LIGHT:                                    # בצ'אט המעבד חלש, והקובץ המוכן ממילא מוגבל בגודלו
        return (1080, 1920)
    short = min(min(i["width"], i["height"]) for i in infos)
    return (1440, 2560) if short >= 1400 else (1080, 1920)


def video_filter(info, size, cx=0.5):
    """סינון לעותק העבודה: 9:16, 30 פריימים, צבע רגיל. cx = מרכז הפנים בצילום רחב."""
    mw, mh = size
    f = []
    if info["fps"] > 45:
        f.append("fps=%d" % FPS)
    f.append("scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd" % (mw, mh))
    f.append("crop=%d:%d:'max(0,min(iw-%d,iw*%.4f-%d/2))':(ih-%d)/2" % (mw, mh, mw, cx, mw, mh))
    if is_hdr(info):
        f.append("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0:param=0.35,"
                 "zscale=t=bt709:m=bt709:r=tv")
    else:
        f.append("scale=in_color_matrix=%s:out_color_matrix=bt709:out_range=tv" % _matrix(info))
    f.append("fps=%d:start_time=0" % FPS)
    f.append("setsar=1,format=yuv420p")
    return ",".join(f)


def sample_frames(path, times, width=480, matrix="bt709"):
    """פריימים בודדים כמערך BGR (לזיהוי פנים ולבחירת שער)."""
    out = []
    info = probe(path)
    h = int(round(info["height"] * width / info["width"] / 2) * 2)
    for t in times:
        raw = run([FFMPEG, "-v", "error", "-ss", "%.3f" % max(0, t), "-i", path, "-frames:v", "1",
                   "-vf", "scale=%d:%d:in_color_matrix=%s" % (width, h, _matrix(info)),
                   "-f", "rawvideo", "-pix_fmt", "bgr24", "-"])
        if len(raw) == width * h * 3:
            out.append((t, np.frombuffer(raw, np.uint8).reshape(h, width, 3)))
    return out


def make_master(sources, work, face_x=None, on_progress=None):
    """מחבר את כל קבצי המקור לעותק עבודה אחד: master.mp4 + voice_raw.wav."""
    work = Path(work)
    infos = [probe(s) for s in sources]
    for s, i in zip(sources, infos):
        if not i["has_video"]:
            raise ToolError("הקובץ %s אינו סרטון" % Path(s).name)
        if not i["has_audio"]:
            raise ToolError("אין קול בקובץ %s" % Path(s).name)
    size = master_size(infos)
    total = sum(i["duration"] for i in infos)
    parts, clips, done = [], [], 0.0
    for k, (src, info) in enumerate(zip(sources, infos)):
        part = work / ("part%02d.mp4" % k)
        wav = work / ("part%02d.wav" % k)
        cx = (face_x or {}).get(str(src), 0.5)
        ffmpeg_progress(
            [FFMPEG, "-i", src,
             "-map", "0:v:0", "-vf", video_filter(info, size, cx),
             "-c:v", "libx264", "-preset", "ultrafast" if LIGHT else "veryfast", "-crf", "14" if LIGHT else "15", "-g", "30", "-bf", "0",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
             "-an", part,
             "-map", "0:a:0", "-vn", "-af", "aresample=48000:async=1:first_pts=0", "-ac", "1", "-c:a", "pcm_s16le", wav],
            info["duration"],
            (lambda p, d=done, i=info: on_progress((d + p * i["duration"]) / total)) if on_progress else None)
        n = probe(part)["nb_frames"] or int(round(info["duration"] * FPS))
        clips.append({"file": str(src), "start": round(sum(c["frames"] for c in clips) / FPS, 4), "frames": n})
        parts.append((part, wav, n))
        done += info["duration"]
    master = work / "master.mp4"
    if len(parts) == 1:
        shutil.move(str(parts[0][0]), master)
    else:
        lst = work / "parts.txt"
        lst.write_text("".join("file '%s'\n" % p[0].name for p in parts), encoding="utf-8")
        joined = work / "joined.part.mp4"
        run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
        os.replace(joined, master)
        lst.unlink()
    # הקול מיושר בדיוק לאורך הפריימים, כדי שלא תצטבר סטייה בין תמונה לקול
    audio = []
    for _, wav, n in parts:
        x = read_wav(wav)[0]
        want = int(round(n * 48000 / FPS))
        audio.append(np.pad(x, (0, max(0, want - len(x))))[:want])
    write_wav(work / "voice_raw.wav", np.concatenate(audio), 48000)
    for p, wav, _ in parts:
        Path(wav).unlink(missing_ok=True)
        Path(p).unlink(missing_ok=True)
    frames = sum(c["frames"] for c in clips)
    return {"size": list(size), "frames": frames, "duration": round(frames / FPS, 3), "clips": clips,
            "source": infos}


def make_proxy(work, on_progress=None):
    """עותק קטן לתצוגה המקדימה. נכתב בצד ומקבל את שמו רק כשהוא שלם."""
    work = Path(work)
    part = work / "proxy.part.mp4"
    run([FFMPEG, "-y", "-v", "error", "-i", work / "master.mp4", "-vf", "scale=540:960:flags=bilinear",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-g", "15", "-an", part],
        priority=LOW_PRIORITY)
    os.replace(part, work / "proxy.mp4")


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        sr, ch, n, sw = w.getframerate(), w.getnchannels(), w.getnframes(), w.getsampwidth()
        raw = w.readframes(n)
    if sw != 2:
        raise ToolError("unexpected wav format")
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr


def write_wav(path, x, sr):
    """x = דגימות, או טבלה עם עמודה לכל ערוץ."""
    y = (np.clip(x, -1, 1) * 32767.0).round().astype(np.int16)
    part = str(path) + ".part"
    with wave.open(part, "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(y.tobytes())
    os.replace(part, path)


def resample16(path):
    raw = run([FFMPEG, "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32)


def clean_voice(work):
    """ניקוי רעש רקע. אם הכלי נכשל – ממשיכים עם הקול המקורי."""
    work = Path(work)
    src, out = work / "voice_raw.wav", work / "voice_clean.wav"
    tmp = work / "df"
    tmp.mkdir(exist_ok=True)
    try:
        hp = work / "voice_hp.wav"
        run([FFMPEG, "-y", "-v", "error", "-i", src, "-af", "highpass=f=70", "-c:a", "pcm_s16le", hp])
        # -D מפצה על ההשהיה של המסנן; -a מגביל את עוצמת הניקוי כדי שהקול יישאר טבעי
        run([DEEPFILTER, "-D", "-a", "24", "-o", tmp, hp], timeout=1800, priority=LOW_PRIORITY)
        x, sr = read_wav(tmp / hp.name)
        ref, _ = read_wav(hp)
        if sr != 48000 or abs(len(x) - len(ref)) > 4800:
            raise ToolError("denoiser length mismatch %d %d" % (len(x), len(ref)))
        x = np.pad(x, (0, max(0, len(ref) - len(x))))[: len(ref)]
        write_wav(out, x, 48000)
        ok = True
    except Exception as e:  # noqa: BLE001 – ניקוי רעש הוא שיפור, לא תנאי
        log("denoise fallback:", e)
        run([FFMPEG, "-y", "-v", "error", "-i", src, "-af", "highpass=f=70,afftdn=nr=10:nf=-45", "-c:a", "pcm_s16le", out])
        ok = False
    shutil.rmtree(tmp, ignore_errors=True)
    (work / "voice_hp.wav").unlink(missing_ok=True)
    return ok
