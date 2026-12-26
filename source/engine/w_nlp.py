# -*- coding: utf-8 -*-
"""תהליך ניתוח דקדוקי (Dicta): לכל מילה – חלק דיבר, תפקיד במשפט ולמי היא קשורה.
שימוש: w_nlp.py <in.json> <out.json>    in = {"sentences": [[מילים], ...]}
"""
import os
import sys

from common import MODELS, read_json, write_json

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
MODEL = MODELS / "dicta-joint"


def main():
    src, dst = sys.argv[1], sys.argv[2]
    sents = read_json(src)["sentences"]
    sys.path.insert(0, str(MODEL))
    import torch
    from transformers import AutoTokenizer
    from transformers.utils import logging as hf_log
    hf_log.set_verbosity_error()
    hf_log.disable_progress_bar()
    from BertForJointParsing import BertForJointParsing
    torch.set_num_threads(6)
    tok = AutoTokenizer.from_pretrained(str(MODEL))
    model = BertForJointParsing.from_pretrained(str(MODEL), dtype=torch.float32)
    model.eval()
    print("P loaded 0.5", flush=True)
    result = []
    for words in sents:
        text = " ".join(words)
        try:
            with torch.inference_mode():
                o = model.predict([text], tok)[0]
        except Exception as e:  # noqa: BLE001 – משפט שלא נותח יחולק לפי כללים בלבד
            print("W", type(e).__name__, str(e)[:200], file=sys.stderr)
            result.append(None)
            continue
        # שיוך הטוקנים של המודל למילים המקוריות לפי מיקום התווים
        spans, pos = [], 0
        for w in words:
            spans.append((pos, pos + len(w)))
            pos += len(w) + 1
        tok2word, toks = [], o["tokens"]
        for t in toks:
            c = (t["offsets"]["start"] + t["offsets"]["end"]) / 2
            k = next((i for i, (a, b) in enumerate(spans) if a <= c <= b), len(spans) - 1)
            tok2word.append(k)
        items = [None] * len(words)
        for ti, t in enumerate(toks):
            k = tok2word[ti]
            if t["morph"]["pos"] == "PUNCT" and items[k] is None:
                items[k] = {"pos": "PUNCT", "dep": "punct", "head": k, "lex": t["token"]}
                continue
            if t["morph"]["pos"] == "PUNCT":
                continue
            if items[k] is not None and items[k]["pos"] != "PUNCT":
                continue
            h = t["syntax"]["dep_head_idx"]
            items[k] = {
                "pos": t["morph"]["pos"], "dep": t["syntax"]["dep_func"],
                "head": tok2word[h] if h >= 0 else -1, "lex": t.get("lex", ""),
                "pre": t["seg"][0] if len(t["seg"]) > 1 else "",
                "suffix": bool(t["morph"].get("suffix")),
                "tense": t["morph"]["feats"].get("Tense", ""),
                "vocab": len(tok.tokenize(t["seg"][-1])),
            }
        ner = []
        for n in o.get("ner_entities", []):
            a = next((i for i, (x, y) in enumerate(spans) if x <= n["start"] < y + 1), None)
            b = next((i for i, (x, y) in enumerate(spans) if x < n["end"] <= y + 1), None)
            if a is not None and b is not None and b >= a:
                ner.append([a, b, n["label"]])
        result.append({"tokens": items, "ner": ner})
    write_json(dst, {"sentences": result})
    print("P done 1", flush=True)


if __name__ == "__main__":
    main()
