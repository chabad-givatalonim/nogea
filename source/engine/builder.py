# -*- coding: utf-8 -*-
"""בניית המסמך הראשוני של סרטון: מה נשאר, איך מחולקות הכתוביות, מה מודגש. רץ פעם אחת בלבד לכל סרטון."""
import numpy as np

import brand
import captions
import cover
import cuts
import learn
import lexicon
import media
import speech
import texts
from common import FPS, log, read_json, run_worker, write_json
from hebrew import bare, ends_sentence, is_cutoff, norm
from moments import is_cta_word


def suspicious(w, tok):
    """מילה שכדאי לעין אנושית לוודא."""
    if w.get("heard") or lexicon.foul(w["t"]):
        return True
    if w.get("learned") or lexicon.mine(w["t"]):
        return False
    if w.get("near") and not lexicon.known(w["t"]):          # לא קיימת בעברית, ויש מילה אמיתית שמתאימה לאותו קול
        return True
    p, alt = w.get("p", 1), w.get("alt")
    if p < 0.5 or (alt and p < 0.93 and norm(alt) != norm(w["t"])):
        return True
    # מילה שלא קיימת באוצר המילים של המודל הדקדוקי ("מגלדת") היא כמעט תמיד טעות תמלול
    pieces = 1 if w.get("sure") else (tok or {}).get("vocab", 1)
    if (tok or {}).get("pos") != "PROPN" and not is_cta_word(w["t"]) and ((pieces >= 3 and p < 0.96) or (pieces == 2 and p < 0.93)):
        return True
    return p < 0.62


def options(f, tip=None):
    """עד שתי הצעות למילה: קודם תיקון שלמדתי ממך, אחר כך מה ששני מעברי התמלול לא הסכימו עליו, ואז מילים שנשמעות דומה."""
    out, alt, heard = [], f.get("alt"), f.get("heard")
    for o in [tip, alt if alt and lexicon.known(alt) else None, *(f.get("near") or [])]:
        if o and norm(o) != norm(f["t"]) and norm(o) not in map(norm, out) and not lexicon.foul(o):
            out.append(o)
    return out[:1] + [bare(heard)] if heard else out[:2]          # מה שנשמע בפועל תמיד נשאר בהישג לחיצה


def level_of(isl, islands):
    """עוצמת הקטע לפי חפיפה בזמן (קטע ארוך יכול היה להתפצל בתמלול)."""
    best = max(islands, key=lambda q: min(q[1], isl["e"]) - max(q[0], isl["s"]), default=None)
    return best[2] if best else None


def analyse(work):
    env = np.load(work / "env.npy")
    islands = read_json(work / "islands.json")["islands"]
    asr = read_json(work / "asr.json")
    toks, junk, med = cuts.build_tokens(asr, [level_of(i, islands) for i in asr["islands"]])
    why, doubts = cuts.find_cuts(toks, med)
    hints = {}
    for d in doubts:
        if d["kind"] == "abandoned":
            if cuts.guess_abandoned(toks, d):
                for k in range(d["i"], d["j"]):
                    why[k] = "abandoned"
            else:
                hints[d["i"]] = "נראה שהמשפט הזה לא הושלם"
        elif all(why[k] is None for k in range(d["i"], d["j"])):
            hints[d["i"]] = "נשמע דומה למשפט שאחריו"
    return env, islands, toks, junk, why, hints


RULES = 2          # עולה כשהכללים לחיתוך ולנוסח משתפרים. סרטון שמחכה לבדיקה ועוד לא נגעו בו נבנה אז מחדש


def build(work, frames, faces, name, parsha):
    env, islands, toks, junk, why, hints = analyse(work)
    hint_t = {round(toks[k]["a"], 3): v for k, v in hints.items()}
    live = [dict(t) for t, w in zip(toks, why) if not w]
    fixed, tips = learn.apply(live, common=lexicon.is_common)
    for f in fixed:
        if f.get("fix") and not f.get("learned"):          # "דקרים" לא קיימת: ההצעה הטובה נכנסת לסרטון, והמקום נשאר מסומן לבדיקה
            f["heard"], f["t"] = f["t"], lexicon.dress(f["t"], f["near"][0])
    lexicon.agree(fixed)
    lexicon.topic(fixed)
    lexicon.echo(fixed)
    tips = lexicon.send(fixed, tips)
    captions.mend(fixed)
    sents = captions.sentences(fixed)
    parses = [None] * len(sents)
    if sents:
        write_json(work / "nlp_in.json", {"sentences": [[fixed[k]["t"] for k in s] for s in sents]})
        try:
            run_worker("w_nlp.py", [work / "nlp_in.json", work / "nlp_out.json"], timeout=900)
            parses = read_json(work / "nlp_out.json")["sentences"]
        except Exception as e:  # noqa: BLE001 – בלי ניתוח דקדוקי החלוקה נשענת על הפסקות ועל רשימות הביטויים
            log("nlp fallback:", e)
    lines, ends, n = [], [], 0
    for s, parse in zip(sents, parses):
        words = [fixed[k]["t"] for k in s]
        times = [(fixed[k]["a"], fixed[k]["b"]) for k in s]
        glue = captions.glue_costs(words, parse)
        segs = captions.segment(words, times, glue, parse)
        hl = captions.highlight(words, times, parse, glue, env, segs)
        ptoks = (parse or {}).get("tokens") or [None] * len(words)
        for k in range(len(words)):
            if ends_sentence(words[k]) and not is_cutoff(words[k]):
                ends.append(times[k][1])
        ends.append(times[-1][1])
        for a, b in segs:
            n += 1
            shown = captions.display_words(words[a:b + 1])
            ws, src = [], []
            for k in range(a, b + 1):
                f = fixed[s[k]]
                g = glue[k] if k < len(glue) else 0
                base = {"t": f["t"], "a": f["a"], "b": f["b"], "p": f.get("p", 1), "g": g}
                other = options(f, tips.get(s[k]))
                if other:
                    base["alts"] = other
                if f.get("learned"):
                    base["raw"] = next((t["t"] for t in live if t["a"] <= f["a"] + 0.005 and t["b"] >= f["b"] - 0.005), f["t"])
                if f.get("heard"):
                    base["raw"] = f["heard"]
                if tips.get(s[k]) or suspicious(f, ptoks[k]):
                    base["sus"] = 1
                src.append(base)
                w = dict(base, t=shown[k - a], h=hl[k])
                if hl[k] and base.get("sus"):
                    w["h"], w["hs"] = 0, 1          # מילה בספק לא נצבעת בזהב; ההדגשה מחכה עד שהמילה מאושרת או מתוקנת
                ws.append(w)
            line = {"id": "L%d" % n, "a": times[a][0], "b": times[b][1], "cut": False, "why": None, "words": ws, "src": src}
            h = hint_t.get(round(times[a][0], 3))
            if h:
                line["doubt"] = h
            lines.append(line)
    i = 0
    while i < len(toks):
        if not why[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(toks) and why[j + 1] == why[i] and toks[j + 1]["a"] - toks[j]["b"] < 1.2:
            j += 1
        n += 1
        ws = [{"t": t["t"], "a": t["a"], "b": t["b"], "p": t["p"], "h": 0, "g": 0} for t in toks[i:j + 1]]
        lines.append({"id": "L%d" % n, "a": toks[i]["a"], "b": toks[j]["b"], "cut": True, "why": why[i], "auto": True,
                      "words": ws, "src": [dict(w) for w in ws]})
        i = j + 1
    lines.sort(key=lambda l: (l["a"], l["b"]))
    ana = {"islands": islands, "junk": junk, "ends": sorted(set(round(e, 3) for e in ends)), "frames": frames}
    doc = {"rev": 1, "next": n + 1, "lines": lines, "broll": [], "texts": {}, "touched": {}}
    segs = cuts.edl(lines, islands, junk, ana["ends"], env, frames)
    doc["side"] = brand.get("side") if brand.get("side") != "auto" else cover.logo_side(faces, segs)
    cand = cover.candidates(faces, segs, env, side=doc["side"])
    doc["cover"] = {"words": texts.hook(doc), "t": cand[0], "cands": cand}
    words = [w["t"] for l in texts.live(doc) for w in l["words"]]
    ana["parsha"] = parsha or texts.find_parsha(name, words) or texts.likely_parsha(words)
    doc["texts"] = texts.build(doc, ana["parsha"])
    return ana, doc


def quick_glue(words):
    """ציון הדבקות למילים אחרי תיקון ידני – לפי הכללים בלבד, בלי מודל."""
    return captions.glue_costs([w["t"] for w in words], None) + [0]


def voice_map(work):
    """איתור קטעי הדיבור מהקול המקורי."""
    x, sr = media.read_wav(work / "voice_raw.wav")
    env = speech.envelope(x, sr)
    np.save(work / "env.npy", env)
    isl = speech.islands(env)
    write_json(work / "islands.json", {"islands": isl, "dur": round(len(x) / sr, 3), "fps": FPS})
    return isl
