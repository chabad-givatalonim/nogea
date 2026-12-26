# -*- coding: utf-8 -*-
"""מפעיל את מנוע העריכה, בלי תלות בספריות.

על המחשב של המשתמש: המערכת המותקנת (מערכת/app/chat.py), עם כל מה שהיא כבר למדה.
בכל מקום אחר, גם בצ'אט רגיל: העותק שבתיקיית engine של הסקיל, עם התמלול שבתוכו. אין מה להוריד.

  python nogea.py check                מה יש כאן ומה חסר
  python nogea.py start open "<קובץ>"  פקודה ארוכה, ברקע. חוזר מיד
  python nogea.py wait                 מה קרה מאז, ואם היא הסתיימה (מחכה עד 45 שניות)
  python nogea.py --help               כל הפקודות
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
MODEL = "https://huggingface.co/ivrit-ai/whisper-large-v3-turbo-ct2/resolve/72ad623a37947395efcc3933132353790e5a12f5/"
FILES = {"config.json": 1405, "preprocessor_config.json": 357, "vocabulary.json": 1068114, "tokenizer.json": 2710337, "model.bin": 1617884968}
LIBS = ("numpy", "pillow", "imageio-ffmpeg", "opencv-python-headless", "faster-whisper")
CHAT = Path(os.environ.get("NOGEA_CHAT") or "/mnt/user-data")          # הסביבה של Claude בצ'אט: לא המחשב של המשתמש


def installed():
    """תיקיית המערכת המותקנת, אם יש כזאת: מעל התיקייה הנוכחית, מעל הסקיל, או על שולחן העבודה.
    NOGEA_SYSTEM=<תיקייה> קובע במפורש איזו, ו-NOGEA_SYSTEM=none מדלג עליה."""
    want = os.environ.get("NOGEA_SYSTEM")
    if want == "none":
        return None
    if want:                                       # מה שצוין במפורש קובע: לא עוברים בשקט למערכת אחרת
        s = next((p for p in (Path(want), Path(want) / "מערכת") if (p / "app" / "chat.py").is_file()), None)
        if not s:
            raise SystemExit("✗ אין מערכת בתיקייה שצוינה ב-NOGEA_SYSTEM: %s" % want)
        return s
    cwd, home_ = Path.cwd(), Path.home()
    near = [cwd, *cwd.parents, *SKILL.parents]
    for desk in (home_ / "Desktop", home_ / "OneDrive" / "Desktop", home_ / "Documents"):
        if desk.is_dir():
            near += [desk] + [d for d in desk.glob("*") if d.is_dir()] + [d for d in desk.glob("*/*") if d.is_dir()]
    for d in near:
        try:
            s = d / "מערכת"
            if (s / "app" / "chat.py").is_file() and (s / "python" / "python.exe").is_file():
                return s
        except OSError:
            continue
    return None


def usable(d):
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / (".try%d" % os.getpid())
        t.write_text("")
        t.unlink()
        return True
    except OSError:
        return False


def home():
    """תיקיית העבודה של העותק הנישא: הסרטונים בעריכה, ומחוץ לצ'אט גם הסרטונים המוכנים. בצ'אט היא קבועה, כי התיקייה הנוכחית משתנה בין פקודות."""
    if os.environ.get("NOGEA_HOME"):
        return Path(os.environ["NOGEA_HOME"]).resolve()
    if CHAT.is_dir():
        return next((d for d in (Path.home() / "nogea-work", Path("/tmp/nogea-work")) if usable(d)), Path("/tmp/nogea-work"))
    return (Path.cwd() / "nogea-work").resolve()


def venv_python():
    v = home() / "venv"
    return next((p for p in (v / "Scripts" / "python.exe", v / "bin" / "python") if p.exists()), None)


def lacks(py, env):
    """מה חסר כדי לערוך: שמות חבילות ל-pip. בדרך כלל כלום."""
    code = ("import importlib.util as u,shutil,os;f=lambda m:u.find_spec(m) is None;"
            "print(' '.join([p for m,p in (('numpy','numpy'),('PIL','pillow')) if f(m)]+"
            "(['imageio-ffmpeg'] if not(os.environ.get('NOGEA_FFMPEG') or shutil.which('ffmpeg')) and f('imageio_ffmpeg') else [])))")
    r = subprocess.run([str(py), "-c", code], capture_output=True, text=True, env=env)
    return r.stdout.split() if r.returncode == 0 else ["numpy", "pillow"]


def ready(py, env):
    """משלים את מה שחסר, רק בסביבה של Claude ורק לתיקיית העבודה. על מחשב של אדם לא מתקינים כלום בלי לשאול."""
    lack = lacks(py, env)
    if lack and CHAT.is_dir():
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--target", str(home() / "libs"), *lack], capture_output=True, env=env)
        lack = lacks(py, env)
        if "imageio-ffmpeg" in lack and shutil.which("apt-get"):
            subprocess.run("apt-get update -qq; apt-get install -y -qq ffmpeg", shell=True, capture_output=True)
            lack = lacks(py, env)
    if lack:
        he = ", ".join("ffmpeg" if x == "imageio-ffmpeg" else x for x in lack)
        if CHAT.is_dir():
            print("✗ חסר כאן %s, וההתקנה בסביבה של Claude לא הצליחה. כנראה הרשת סגורה. המשתמש פותח אותה כך: Settings > Capabilities, בחלק של Code execution, ואז שיחה חדשה." % he)
        else:
            print("✗ חסר כאן %s. אחרי אישור של המשתמש, פעם אחת: python \"%s\" setup" % (he, Path(__file__).resolve()))
        return False
    return True


def fetch(url, dst, size):
    """הורדה שממשיכה מאיפה שנעצרה, עם בדיקת גודל."""
    part, last = dst.with_name(dst.name + ".part"), "גודל לא מתאים"
    for _ in range(8):
        have = part.stat().st_size if part.exists() else 0
        if have == size:
            break
        if have > size:
            part.unlink()
            have = 0
        req = urllib.request.Request(url, headers={"User-Agent": "video-helper", **({"Range": "bytes=%d-" % have} if have else {})})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                got, told = have if r.status == 206 else 0, 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    got += len(b)
                    if got - told > 150e6:
                        told = got
                        print("  %s: %d%%" % (dst.name, 100 * got / size), flush=True)
        except OSError as e:
            last = e
    if not part.exists() or part.stat().st_size != size:
        raise SystemExit("✗ ההורדה של %s לא הצליחה (%s)" % (dst.name, last))
    os.replace(part, dst)


def setup(big):
    """מחשב אחר, בלי המערכת: סביבת Python נפרדת עם הספריות. ‎--big מוסיף את מודל התמלול הגדול (1.6GB), המדויק יותר."""
    s = installed()
    if s:
        print("המערכת כבר מותקנת כאן (%s), ואין צורך בהכנה." % s)
        return 0
    if sys.version_info < (3, 9):
        raise SystemExit("✗ צריך Python 3.9 ומעלה")
    base = home()
    base.mkdir(parents=True, exist_ok=True)
    py = venv_python()
    if not py:
        r = subprocess.run([sys.executable, "-m", "venv", str(base / "venv")], capture_output=True, text=True)
        py = venv_python()
        if r.returncode or not py or subprocess.run([str(py), "-m", "pip", "--version"], capture_output=True).returncode:
            shutil.rmtree(base / "venv", ignore_errors=True)
            raise SystemExit("✗ אי אפשר ליצור כאן סביבת Python. ב-Linux: apt-get install -y python3-venv, ואז שוב setup.\n%s" % (r.stderr or r.stdout)[-400:])
    libs = LIBS if big else LIBS[:4]
    print("מתקין ספריות: " + ", ".join(libs), flush=True)
    subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", *libs], check=True)
    if big:
        dst = Path(os.environ.get("NOGEA_MODELS") or base / "models") / "whisper-he-turbo"
        dst.mkdir(parents=True, exist_ok=True)
        for name, size in FILES.items():
            if not (dst / name).exists() or (dst / name).stat().st_size != size:
                print("מוריד %s (%.0fMB) מ-huggingface.co" % (name, size / 1e6), flush=True)
                fetch(MODEL + name, dst / name, size)
    return run(["check"])


def command(args):
    """(הפקודה, הסביבה) או None אם חסר משהו."""
    s = installed()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if s:
        py = s / "python" / "python.exe"
        return [str(py if py.is_file() else sys.executable), "-X", "utf8", str(s / "app" / "chat.py"), *args], env
    py = venv_python() or sys.executable
    env.setdefault("NOGEA_HOME", str(home()))
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    env["PYTHONPATH"] = os.pathsep.join(x for x in (env.get("PYTHONPATH"), str(home() / "libs")) if x)
    if CHAT.is_dir() and usable(CHAT / "outputs"):
        env.setdefault("NOGEA_OUT", str(CHAT / "outputs"))          # מכאן המשתמש מוריד את הסרטון
    if args[:1] != ["--help"] and not ready(py, env):
        return None
    return [str(py), "-X", "utf8", str(SKILL / "engine" / "chat.py"), *args], env


def run(args):
    c = command(args)
    if not c:
        return 2
    try:
        return subprocess.run(c[0], env=c[1]).returncode
    except KeyboardInterrupt:
        return 130


# ---------- פקודה ארוכה ברקע ----------
def note():
    return home() / "running.json"


def alive(pid):
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True, errors="replace")
        return str(pid) in r.stdout
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def start(args):
    c = command(args)
    if not c:
        return 2
    home().mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads(note().read_text(encoding="utf-8"))
        if not Path(old["end"]).exists() and alive(old["pid"]):
            print("✗ הפקודה הקודמת (%s) עדיין עובדת: wait" % old["cmd"])
            return 2
    except (OSError, ValueError, KeyError):
        pass
    log, end = home() / "running.txt", home() / "running.end"
    if end.exists():
        end.unlink()
    keep = ("import os,subprocess as s,sys;f=open(sys.argv[2],'wb');r=s.run(sys.argv[3:],stdin=s.DEVNULL,stdout=f,stderr=f).returncode;"
            "f.close();o=open(sys.argv[1]+'.t','w');o.write(str(r));o.close();os.replace(sys.argv[1]+'.t',sys.argv[1])")
    away = {"creationflags": 0x08000200} if os.name == "nt" else {"start_new_session": True}          # בלי חלון, ולא נעצר יחד עם הפקודה שהפעילה אותו
    log.write_bytes(b"")
    p = subprocess.Popen([sys.executable, "-c", keep, str(end), str(log), *c[0]], env=c[1], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **away)
    note().write_text(json.dumps({"pid": p.pid, "cmd": args[0], "log": str(log), "end": str(end), "at": 0, "t": time.time()}), encoding="utf-8")
    return wait(8)


def wait(seconds=45):
    try:
        n = json.loads(note().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("אין פקודה שרצה ברקע")
        return 0
    t0, end = time.time(), Path(n["end"])
    while time.time() - t0 < seconds and not end.exists() and alive(n["pid"]):
        time.sleep(0.5)
    live = not end.exists() and alive(n["pid"])
    new = Path(n["log"]).read_bytes()[n["at"]:]
    if live:
        new = new[:new.rfind(b"\n") + 1]                       # שורה שעוד נכתבת מחכה לפעם הבאה
    n["at"] += len(new)
    note().write_text(json.dumps(n), encoding="utf-8")
    text = new.decode("utf-8", "replace").strip()
    if text:
        print(text)
    if live:
        print("== %s עדיין עובד (עברו %d שניות). שוב: wait" % (n["cmd"], time.time() - n["t"]))
        return 0
    if not end.exists():
        print("== %s נעצר באמצע. להריץ שוב את אותה פקודה: ממשיכים מאותה נקודה" % n["cmd"])
        return 3
    code = int(end.read_text().strip() or 1)
    print("== %s הסתיים%s" % (n["cmd"], "" if code == 0 else " עם תקלה (%d)" % code))
    return code


if __name__ == "__main__":
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    a = sys.argv[1:] or ["--help"]
    if a[0] == "setup":
        sys.exit(setup("--big" in a))
    if a[0] == "start" and len(a) > 1:
        sys.exit(start(a[1:]))
    if a[0] == "wait":
        sys.exit(wait(float(a[1]) if len(a) > 1 else 45))
    if a[0] == "--help":
        print(__doc__, flush=True)
    sys.exit(run(a))
