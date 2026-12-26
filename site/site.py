# -*- coding: utf-8 -*-
"""What a browser has instead of a computer. The engine in source/engine runs here as it is; only the doors it goes out through are
changed: other programs, threads, the network. Loaded first by worker.js, under the name site_."""
import concurrent.futures
import subprocess
import sys
import threading

import browser                                    # worker.js


# ---------- no threads: the work is done at once ----------
class Now(threading.Thread):
    def start(self):
        self.run()

    def join(self, timeout=None):
        pass


class Never:
    """threading.Timer: nothing runs long enough here to be stopped by a clock."""

    def __init__(self, *a, **k):
        pass

    def start(self):
        pass

    cancel = join = start


class Pool(concurrent.futures.Executor):
    def __init__(self, *a, **k):
        pass

    def submit(self, fn, /, *a, **k):
        f = concurrent.futures.Future()
        try:
            f.set_result(fn(*a, **k))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        return f

    def map(self, fn, *its, **k):
        return [fn(*a) for a in zip(*its)]


threading.Thread, threading.Timer, concurrent.futures.ThreadPoolExecutor = Now, Never, Pool


# ---------- no other programs: only ffmpeg, in the same worker ----------
def run(cmd, stdout=None, stderr=None, capture_output=False, check=False, **k):
    cmd = [str(c) for c in cmd]
    if not cmd[0].endswith("ffmpeg"):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])
    r = browser.ffmpeg(cmd[1:])
    out, err = r.out.to_bytes(), r.err.encode()
    if check and r.code:
        raise subprocess.CalledProcessError(r.code, cmd, out, err)
    want = subprocess.PIPE
    return subprocess.CompletedProcess(cmd, r.code, out if capture_output or stdout == want else None, err if capture_output or stderr == want else None)


subprocess.run = run
