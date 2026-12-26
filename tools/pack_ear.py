# -*- coding: utf-8 -*-
"""The transcription model for browsers. They cannot open xz, so ear.bin ("EAR1") becomes "EAR2": the same numbers with a plain JSON
header, and with its first four parts packed by zlib.

    python3 tools/pack_ear.py source/assets/ear.bin lib/ear/ear.bin
"""
import hashlib
import json
import lzma
import struct
import sys
import zlib
from pathlib import Path


def pack(raw):
    if raw[:4] != b"EAR1":
        raise SystemExit("not an EAR1 file")
    size = struct.unpack("<I", raw[4:8])[0]
    H, at, blobs = json.loads(lzma.decompress(raw[8:8 + size])), 8 + size, []
    for n in H["blobs"]:
        blobs.append(raw[at:at + n])
        at += n
    if at != len(raw):
        raise SystemExit("the file is not whole")
    blobs[:4] = [zlib.compress(lzma.decompress(b), 9) for b in blobs[:4]]
    H["blobs"] = [len(b) for b in blobs]
    head = json.dumps(H, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return b"EAR2" + struct.pack("<I", len(head)) + head + b"".join(blobs), H


if __name__ == "__main__":
    src, dst = map(Path, sys.argv[1:3])
    out, H = pack(src.read_bytes())
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(out)
    print("%s: %d bytes, sha256 %s" % (dst, len(out), hashlib.sha256(out).hexdigest()))
    print("parts:", H["blobs"], "matrices:", len(H["mats"]), "weights: %.1fM" % (H["n"] / 1e6), "far:", H["far"], "lanes:", H["lanes"])
