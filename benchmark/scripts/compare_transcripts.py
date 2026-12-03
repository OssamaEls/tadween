#!/usr/bin/env python3
"""Compare two Arabic transcripts (no ground truth): agreement WER/CER + divergent passages.

Usage: python benchmark/scripts/compare_transcripts.py REF.md HYP.md OUT_DIR [--ref-name A] [--hyp-name B]

Both files are normalised the same way before comparison: Markdown, punctuation,
tashkeel, tatweel removed; alef/hamza forms -> ا, ى -> ي, ة -> ه; Arabic-Indic digits -> ASCII.
Because neither side is a verified reference, "WER" here is a disagreement rate.
"""
import argparse
import difflib
import json
import re
from pathlib import Path

import jiwer

DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
MD = re.compile(r"^#+\s.*$|^---+$|^>\s?|\*+|_+|`+", re.M)


def norm(text, drop_headings=True):
    if drop_headings:
        text = re.sub(r"^#+\s.*$", " ", text, flags=re.M)
    text = MD.sub(" ", text)
    text = re.sub(r"\[\d\d:\d\d:\d\d\]", " ", text)
    text = DIAC.sub("", text)
    text = re.sub("[إأآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref")
    ap.add_argument("hyp")
    ap.add_argument("out_dir")
    ap.add_argument("--ref-name", default="A")
    ap.add_argument("--hyp-name", default="B")
    ap.add_argument("--min-span", type=int, default=4, help="report diff spans >= N words")
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    r = norm(Path(a.ref).read_text(encoding="utf-8"))
    h = norm(Path(a.hyp).read_text(encoding="utf-8"))
    m = jiwer.process_words(r, h)
    cer = jiwer.cer(r, h)
    rw, hw = r.split(), h.split()

    sm = difflib.SequenceMatcher(None, rw, hw, autojunk=False)
    spans = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if max(i2 - i1, j2 - j1) >= a.min_span:
            spans.append({
                "type": tag, "ref_pos": i1, "ref_words": i2 - i1, "hyp_words": j2 - j1,
                "context": " ".join(rw[max(0, i1 - 6):i1]),
                a.ref_name: " ".join(rw[i1:i2]), a.hyp_name: " ".join(hw[j1:j2]),
            })
    stats = {
        "ref": a.ref_name, "hyp": a.hyp_name,
        "ref_words": len(rw), "hyp_words": len(hw),
        "disagreement_wer": round(m.wer, 4), "disagreement_cer": round(cer, 4),
        "substitutions": m.substitutions, "deletions_vs_ref": m.deletions,
        "insertions_vs_ref": m.insertions, "hits": m.hits,
        "long_diff_spans": len(spans),
        "words_only_in_ref_long_spans": sum(s["ref_words"] for s in spans if s["type"] == "delete"),
        "words_only_in_hyp_long_spans": sum(s["hyp_words"] for s in spans if s["type"] == "insert"),
    }
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    (out / "diff_spans.json").write_text(json.dumps(spans, ensure_ascii=False, indent=2))
    (out / f"{a.ref_name}.norm.txt").write_text(r)
    (out / f"{a.hyp_name}.norm.txt").write_text(h)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
