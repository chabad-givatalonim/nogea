# -*- coding: utf-8 -*-
"""ffmpeg for browsers, without the functions that choke Safari.

Safari compiles every busy function a second time, for speed, unless it is longer than 100,000 bytes (maximumOMGCandidateCost in WebKit). On some of the
very long functions of ffmpeg this goes on for minutes in the background and takes more than a gigabyte, long after ffmpeg itself is done, and an iPhone
closes such a page. So the longest functions get an empty block at their end that is never entered, and are left alone. What they do does not change.

    python3 tools/calm_ffmpeg.py ffmpeg-core.wasm lib/ffmpeg/ffmpeg-core.wasm.gz [shortest function to lengthen, 30000 when not said]

ffmpeg-core.wasm is dist/esm/ffmpeg-core.wasm of the npm package @ffmpeg/core.
"""
import gzip
import hashlib
import sys
from pathlib import Path

ENOUGH = 100100


def number(b, i):
    n = shift = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 127) << shift
        shift += 7
        if x < 128:
            return n, i


def leb(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def longer(body):
    """The same function, and before its end: block, leave it at once, nothing, nothing, nothing..., end of the block"""
    if body[-1:] != b"\x0b":
        raise SystemExit("a function without an end")
    return body[:-1] + b"\x02\x40\x0c\x00" + b"\x01" * (ENOUGH - len(body)) + b"\x0b\x0b"


def calm(raw, least, only=None):
    if raw[:8] != b"\0asm\1\0\0\0":
        raise SystemExit("not a wasm file")
    out, done, at = bytearray(raw[:8]), [], 8
    while at < len(raw):
        kind = raw[at]
        size, i = number(raw, at + 1)
        end = i + size
        if kind != 10:                                 # everything but the code stays as it is
            out += raw[at:end]
        else:
            count, i = number(raw, i)
            code = bytearray(leb(count))
            for k in range(count):
                n, i = number(raw, i)
                body = raw[i:i + n]
                i += n
                if least <= n <= 100000 and (only is None or k in only):
                    body = longer(body)
                    done.append((k, n))
                code += leb(len(body)) + body
            out += bytes([10]) + leb(len(code)) + code
        at = end
    return bytes(out), done


if __name__ == "__main__":
    src, dst = map(Path, sys.argv[1:3])
    raw = src.read_bytes()
    raw = gzip.decompress(raw) if src.suffix == ".gz" else raw
    out, done = calm(raw, int(sys.argv[3]) if len(sys.argv) > 3 else 30000, set(map(int, sys.argv[4].split(","))) if len(sys.argv) > 4 else None)
    dst.write_bytes(gzip.compress(out, 9, mtime=0))
    print("from sha256 %s, %d bytes" % (hashlib.sha256(raw).hexdigest(), len(raw)))
    print("to   sha256 %s, %d bytes; %d packed" % (hashlib.sha256(out).hexdigest(), len(out), dst.stat().st_size))
    print("%d functions are longer now, of %d to %d bytes" % (len(done), min(n for _, n in done), max(n for _, n in done)))
