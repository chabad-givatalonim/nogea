# -*- coding: utf-8 -*-
"""נתיבים, הגדרות וקריאה/כתיבה בטוחה של קבצים."""
import ctypes
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

APP = Path(__file__).resolve().parent
SYS = APP.parent
ROOT = SYS.parent


def _first(*paths):
    """הנתיב הראשון שקיים, ואם אין אף אחד – הראשון ברשימה."""
    paths = [Path(p) for p in paths if p]
    return next((p for p in paths if p.exists()), paths[0])


# המערכת המותקנת מביאה איתה הכול. כשאותו מנוע רץ מצ'אט (chat.py), המקומות מגיעים ממשתני הסביבה, והכלים – ממה שיש במחשב
_env, KIT = os.environ.get, SYS / "assets"
LIGHT = not (SYS / "models").exists() or _env("NOGEA_LIGHT") == "1"          # בלי המערכת המותקנת: עובדים עם הכלים הקלים שבאו עם הסקיל


def _wheel_ffmpeg():
    """סביבה בלי ffmpeg, אבל עם הספרייה שמביאה אותו איתה."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


FFMPEG = _first(SYS / "ffmpeg" / "ffmpeg.exe", _env("NOGEA_FFMPEG"), shutil.which("ffmpeg") or _wheel_ffmpeg() or "ffmpeg")
FFPROBE = _first(SYS / "ffmpeg" / "ffprobe.exe", None if _env("NOGEA_FFMPEG") else shutil.which("ffprobe"))          # אין? media.probe קורא את הפרטים מ-ffmpeg עצמו
DEEPFILTER = _first(SYS / "ffmpeg" / "deep-filter.exe", shutil.which("deep-filter"))
PYTHON = _first(SYS / "python" / "python.exe", sys.executable)
FONTS = _first(SYS / "fonts", KIT / "fonts")
MODELS = Path(_env("NOGEA_MODELS") or SYS / "models")
DATA = Path(_env("NOGEA_DATA") or SYS / "data")
SHARED = Path(_env("NOGEA_SHARED") or DATA)          # המילון, מדף התמונות והחשבון: משותפים למערכת ולצ'אט
PROJECTS = DATA / "projects"
LIBRARY = SHARED / "library"
WEB = APP / "web"
LOGOS = _first(ROOT / "לוגו לסרטון", KIT / "logos")

RAW_DIR = Path(_env("NOGEA_RAW") or ROOT / "1 - סרטונים גולמיים")
OUT_DIR = Path(_env("NOGEA_OUT") or ROOT / "2 - מוכן לפרסום")
MUSIC_DIR = Path(_env("NOGEA_MUSIC") or ROOT / "3 - מנגינות")

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".3gp", ".mts", ".m2ts"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif", ".avif", ".jfif"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".oga", ".opus", ".flac", ".wma", ".aif", ".aiff", ".amr"}

FPS = 30
W, H = 1080, 1920
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
LOW_PRIORITY = 0x00004000 if os.name == "nt" else 0  # BELOW_NORMAL

DEFAULT_SETTINGS = {
    "review_first": 5,          # כמה סרטונים ראשונים עוברים בדיקה
    "mode": "auto",             # auto = בדיקה ב-5 הראשונים ואז לבד; review = תמיד בדיקה
    "caption_y": 0.685,         # מרכז הכתובית (חלק מגובה המסך)
    "loudness": -14.0,
    "zoom": True,
    "pics": True,               # המערכת מכינה לבד תמונות וקטעים לרגעים שנבחרו
    "music": None,              # המנגינה הקבועה לסרטונים הבאים: {name, start, level}. None = בלי
}

for _d in (DATA, PROJECTS, LIBRARY, RAW_DIR, OUT_DIR, MUSIC_DIR):
    _d.mkdir(parents=True, exist_ok=True)

_io_lock = threading.RLock()


def read_json(path, default=None):
    path = Path(path)
    for p in (path, path.with_suffix(path.suffix + ".bak")):
        for i in range(12):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except (FileNotFoundError, ValueError):
                break
            except OSError:                    # תפוס לרגע (אנטי-וירוס, או שמירה מהחלון השני): מחכים, ולא מתחילים מאפס
                time.sleep(0.02 + 0.01 * i)
    return default


def _replace(src, dst):
    # אנטי-וירוס יכול לנעול קובץ לרגע; מנסים שוב במקום לאבד שמירה
    for i in range(40):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(0.05 + 0.02 * i)
    os.replace(src, dst)


def write_json(path, obj, backup=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, ensure_ascii=False, indent=1)
    with _io_lock:
        tmp = path.with_name(path.name + ".%d.%d.tmp" % (os.getpid(), threading.get_ident()))
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if backup and path.exists():
            bak = path.with_suffix(path.suffix + ".bak")
            try:
                with open(path, "rb") as a, open(str(bak) + ".tmp", "wb") as b:
                    b.write(a.read())
                _replace(str(bak) + ".tmp", bak)
            except OSError:
                pass
        _replace(tmp, path)


def settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(DATA / "settings.json", {}) or {})
    return s


def save_settings(changes):
    with _io_lock:
        s = read_json(DATA / "settings.json", {}) or {}
        s.update(changes)
        write_json(DATA / "settings.json", s, backup=True)
    return settings()


def log(*parts):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(p) for p in parts)
    try:
        p = DATA / "log.txt"
        if p.exists() and p.stat().st_size > 2_000_000:
            _replace(p, DATA / "log.old.txt")
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if sys.stdout is not None:
        try:
            print(line, flush=True)
        except (OSError, ValueError, UnicodeEncodeError):
            pass


def log_exc(where):
    log("ERROR", where, traceback.format_exc())


def safe_name(s, limit=90):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:limit].strip(" .") or "סרטון"


class ToolError(RuntimeError):
    pass


BROWSERS = [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe"]


def browser_paths():
    if os.name == "nt":
        return [p for p in (os.path.expandvars(b) for b in BROWSERS) if os.path.exists(p)]
    names = [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge")]
    apps = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    homes = [_env("PLAYWRIGHT_BROWSERS_PATH"), Path.home() / ".cache" / "ms-playwright", "/opt/pw-browsers", "/ms-playwright"]
    kits = [str(f) for h in homes if h for f in sorted(Path(h).glob("chromium-*/chrome-linux*/chrome"), reverse=True)]
    return list(dict.fromkeys(p for p in names + apps + kits if p and os.path.exists(p)))


def big_ear():
    """האם יש כאן את מודל התמלול הגדול של המערכת. בלעדיו מתמלל המודל הקטן שמגיע עם הסקיל."""
    return (MODELS / "whisper-he-turbo" / "model.bin").exists() and not (LIGHT and (KIT / "ear.bin").exists() and importlib.util.find_spec("faster_whisper") is None)


def cores():
    """כמה ליבות באמת עומדות לרשותנו. בשרת המספר שמערכת ההפעלה מציגה גדול לפעמים בהרבה ממה שמותר להשתמש בו."""
    n = os.cpu_count() or 2
    try:
        n = min(n, len(os.sched_getaffinity(0)))
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        n = min(n, max(1, round(int(quota) / int(period))))
    except (AttributeError, OSError, ValueError):
        pass
    return max(1, min(8, n))


class Lazy:
    """ספרייה כבדה שנטענת רק בשימוש הראשון, כדי שהמערכת תעלה מהר גם מיד אחרי הדלקת המחשב."""
    def __init__(self, name):
        self._name = name

    def __getattr__(self, key):
        value = getattr(importlib.import_module(self._name), key)
        setattr(self, key, value)
        return value


if (APP / "lite").exists():
    sys.path.append(str(APP / "lite"))          # בסוף הרשימה: ספרייה אמיתית שמותקנת כאן קודמת לתחליף הקל שלה
cv2 = Lazy("cv2")


def cool_cores():
    """מעבד עם שני סוגי ליבות: מסכה של הליבות החסכוניות (0 = אין כאלה, או פחות מדי).
    העבודה הכבדה רצה רק עליהן: במדידה 8 שניות במקום 7, והמחשב נשאר קריר והליבות המהירות פנויות למשתמש."""
    try:
        k, n = ctypes.WinDLL("kernel32"), ctypes.c_uint32()
        k.GetSystemCpuSetInformation(None, 0, ctypes.byref(n), None, 0)
        buf = (ctypes.c_ubyte * n.value)()
        if not k.GetSystemCpuSetInformation(buf, n, ctypes.byref(n), None, 0):
            return 0
        raw, at, kinds = bytes(buf), 0, {}
        while at + 32 <= len(raw):                                      # SYSTEM_CPU_SET_INFORMATION
            if raw[at + 4: at + 8] == b"\0" * 4 and raw[at + 12: at + 14] == b"\0\0" and raw[at + 14] < 64:
                kinds.setdefault(raw[at + 18], []).append(raw[at + 14])
            at += int.from_bytes(raw[at: at + 4], "little") or 32
        low = kinds[min(kinds)] if len(kinds) > 1 else []
        return sum(1 << i for i in low) if len(low) >= 6 else 0
    except Exception:  # noqa: BLE001
        return 0


def _make_job():
    """קבוצת תהליכים של Windows שנסגרת יחד עם המערכת, ורצה על הליבות החסכוניות."""
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        job, info = k.CreateJobObjectW(None, None), (ctypes.c_ubyte * 144)()
        mask = cool_cores()
        ctypes.c_uint32.from_buffer(info, 16).value = 0x2000 | (0x10 if mask else 0)            # KILL_ON_JOB_CLOSE, AFFINITY
        ctypes.c_size_t.from_buffer(info, 48).value = mask
        return (k, job) if job and k.SetInformationJobObject(job, 9, info, 144) else None
    except Exception:  # noqa: BLE001
        return None


_job = _make_job()


def adopt(p):
    """תהליך עזר ארוך: אם המערכת נסגרת בפתאומיות, גם הוא נסגר ולא נשאר לרוץ ברקע."""
    if _job:
        _job[0].AssignProcessToJobObject(_job[1], int(p._handle))
    return p


def run(cmd, timeout=None, capture=True, priority=0):
    """מריץ כלי חיצוני בלי חלון, ומחזיר stdout. בשגיאה – זורק הודעה קריאה."""
    p = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                       stderr=subprocess.PIPE, timeout=timeout,
                       creationflags=NO_WINDOW | priority)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace")[-1500:]
        raise ToolError("%s failed (%d): %s" % (Path(str(cmd[0])).name, p.returncode, err))
    return p.stdout


def ffmpeg_progress(cmd, total_s, on_progress=None, priority=0):
    """מריץ ffmpeg ומדווח התקדמות 0..1."""
    cmd = [str(c) for c in cmd]
    cmd = [cmd[0], "-hide_banner", "-nostdin", "-y", "-v", "error", "-progress", "pipe:1", "-nostats"] + cmd[1:]
    p = adopt(subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=NO_WINDOW | priority))
    err = []
    t = threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True)
    t.start()
    for raw in p.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("out_time_us=") and on_progress and total_s:
            try:
                on_progress(max(0.0, min(1.0, int(line.split("=")[1]) / 1e6 / total_s)))
            except ValueError:
                pass
    p.wait()
    t.join(5)
    if p.returncode != 0:
        raise ToolError("ffmpeg failed: " + (b"".join(err)).decode("utf-8", "replace")[-1500:])


def run_worker(script, args, on_line=None, timeout=3600, cancelled=None):
    """מריץ שלב כבד בתהליך נפרד, כדי שהזיכרון ישתחרר מיד בסופו."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    p = adopt(subprocess.Popen([str(PYTHON), "-X", "utf8", str(APP / script)] + [str(a) for a in args],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=NO_WINDOW | LOW_PRIORITY, env=env, cwd=str(APP)))
    err = []
    t = threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True)
    t.start()
    killer = threading.Timer(timeout, p.kill)
    killer.daemon = True
    killer.start()
    if cancelled:
        def watch():
            while p.poll() is None:
                if cancelled():
                    p.kill()
                    return
                time.sleep(0.3)
        threading.Thread(target=watch, daemon=True).start()
    try:
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if on_line and line:
                on_line(line)
        p.wait()
    finally:
        killer.cancel()
        if p.poll() is None:
            p.kill()
            p.wait()
    t.join(5)
    if cancelled and cancelled():
        raise ToolError("בוטל")
    if p.returncode != 0:
        raise ToolError("%s: %s" % (script, (b"".join(err)).decode("utf-8", "replace")[-1800:]))
