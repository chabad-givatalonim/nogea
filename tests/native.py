# -*- coding: utf-8 -*-
"""The ordinary Python side of the comparisons: the same engine, the same steps, on this computer.

    python3 tests/native.py steps <work folder>      voice_raw.wav -> clean voice, speech map, transcript, captions
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def engine(home):
    """The engine's modules, with every folder of theirs inside home."""
    home = Path(home).resolve()
    for k, d in {"NOGEA_DATA": "data", "NOGEA_SHARED": "data", "NOGEA_RAW": "raw", "NOGEA_OUT": "out", "NOGEA_MUSIC": "tunes"}.items():
        os.environ[k] = str(home / d)
    os.environ["NOGEA_LIGHT"] = "1"
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(ROOT / "source" / "engine")]
    import common
    return common


def steps(work):
    work = Path(work).resolve()
    engine(work.parent)
    import builder
    import media
    import w_ear
    took = {}

    def timed(name, f):
        t = time.time()
        r = f()
        took[name] = round(time.time() - t, 2)
        return r
    timed("clean", lambda: media.clean_voice(work))
    timed("map", lambda: builder.voice_map(work))
    sys.argv = ["w_ear.py", str(work)]
    timed("ear", w_ear.main)
    frames = int(json.loads((work / "islands.json").read_text())["dur"] * 30)
    ana, doc = timed("build", lambda: builder.build(work, frames, [], "בדיקה", None))
    (work / "native.json").write_text(json.dumps([ana, doc], ensure_ascii=False, indent=1), encoding="utf-8")
    return took, ana, doc


if __name__ == "__main__":
    took, ana, doc = steps(sys.argv[2])
    print(json.dumps(took))
    for l in doc["lines"]:
        print("%6.2f %6.2f %s %s" % (l["a"], l["b"], "✗ %-10s" % l["why"] if l["cut"] else "  " + " " * 10, " ".join(w["t"] + ("*" if w.get("h") else "") + ("?" if w.get("sus") else "") for w in l["words"])))
