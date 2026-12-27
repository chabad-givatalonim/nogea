# The ready pictures of the site: shelf/<idea>-<number>.jpg, a small copy for the screen in shelf/small/, and the list in shelf/shelf.json. The ideas are those of the
# engine (scenes.py and knowledge.py). Whoever puts a picture in has looked at it: the form of holy things, head coverings, modest clothes, hands and faces.
#   python3 tools/shelf.py                          what is there, and which ideas have no picture yet
#   python3 tools/shelf.py add <idea> <picture> …   puts pictures in, after those that the idea already has
#   python3 tools/shelf.py out <file.jpg> …         takes pictures out. Their numbers are not used again, because a phone may still hold the old picture under that name
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SHELF, LIST = ROOT / "shelf", ROOT / "shelf" / "shelf.json"
sys.path.insert(0, str(ROOT / "source" / "engine"))
import knowledge  # noqa: E402
import scenes  # noqa: E402

IDEAS = [k for k in [*knowledge.BY_ID, *scenes.BY_ID] if k != "rebbe"]          # the Rebbe: only a real photograph, from the person who makes the video


def save(d):
    rows = ["  %s: %s" % (json.dumps(k), json.dumps(d[k])) for k in IDEAS + ["gone"] if d.get(k)]
    LIST.write_text("{\n" + ",\n".join(rows) + "\n}\n" if rows else "{}\n", encoding="utf-8")


def main(what="", *args):
    d = json.loads(LIST.read_text(encoding="utf-8"))
    if what == "add":
        kid, *files = args
        if kid not in IDEAS:
            sys.exit("no such idea: " + kid)
        for f in files:
            n = max([0] + [int(x.rsplit("-", 1)[1][:-4]) for x in d.get(kid, []) + d.get("gone", []) if x.rsplit("-", 1)[0] == kid]) + 1
            im, name = ImageOps.exif_transpose(Image.open(f)).convert("RGB"), "%s-%d.jpg" % (kid, n)
            ImageOps.fit(im, (864, 1536), Image.LANCZOS).save(SHELF / name, quality=84, optimize=True, progressive=True)
            (SHELF / "small").mkdir(exist_ok=True)
            ImageOps.fit(im, (180, 320), Image.LANCZOS).save(SHELF / "small" / name, quality=78, optimize=True)
            d.setdefault(kid, []).append(name)
            print(name, (SHELF / name).stat().st_size // 1000, "KB")
        save(d)
    elif what == "out":
        for f in args:
            d[f.rsplit("-", 1)[0]].remove(f)
            d.setdefault("gone", []).append(f)
            for p in (SHELF / f, SHELF / "small" / f):
                p.unlink(missing_ok=True)
        save(d)
    else:
        have = [k for k in IDEAS if d.get(k)]
        print("%d pictures for %d of %d ideas, %.1f MB" % (sum(len(d[k]) for k in have), len(have), len(IDEAS), sum(p.stat().st_size for p in SHELF.rglob("*.jpg")) / 1e6))
        print("none yet:", " ".join(k for k in IDEAS if k not in have))


main(*sys.argv[1:])
