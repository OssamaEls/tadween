#!/usr/bin/env python3
"""One table for several transcripts of the same lecture: size, speed, disagreement, name hits.

Usage:
    python benchmark/scripts/asr_scoreboard.py --ref jais=PATH.md --ref hydrogen=PATH.md \
        [--glossary benchmark/glossary.txt] [--out scoreboard.md] NAME=TRANSCRIPT.md ...

There is no gold transcript yet, so "vs X" columns are disagreement rates, not accuracy.
"glossary hits" counts how often each engine spells a glossary term exactly (after the same
normalisation as compare_transcripts.py); it is a cheap proxy for rare-name quality, and is
only meaningful next to the cloud reference's count for the same term.
"""
import argparse
import json
import sys
from pathlib import Path

import jiwer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_transcripts import norm  # noqa: E402


def kv(s):
    k, _, v = s.partition("=")
    if not v:
        raise argparse.ArgumentTypeError(f"expected NAME=PATH, got {s!r}")
    return k, Path(v)


def count(term, words):
    t = term.split()
    n = len(t)
    return sum(words[i:i + n] == t for i in range(len(words) - n + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hyps", nargs="+", type=kv)
    ap.add_argument("--ref", action="append", type=kv, default=[])
    ap.add_argument("--glossary")
    ap.add_argument("--out")
    a = ap.parse_args()

    texts = {}
    for name, p in a.ref + a.hyps:
        if p.exists():
            texts[name] = norm(p.read_text(encoding="utf-8")).split()
        else:
            print(f"missing: {name}={p}", file=sys.stderr)
    terms = []
    if a.glossary:
        terms = [l.strip() for l in Path(a.glossary).read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
    nterms = [" ".join(norm(t).split()) for t in terms]

    refs = [n for n, _ in a.ref if n in texts]
    rows = []
    for name, p in a.ref + a.hyps:
        if name not in texts:
            continue
        run = {}
        rj = p.parent / "run.json"
        if rj.exists():
            run = json.loads(rj.read_text())
        row = {"name": name, "words": len(texts[name]),
               "rtf": run.get("rtf", ""), "truncated": run.get("truncated", "")}
        for r in refs:
            row[f"vs {r}"] = "—" if r == name else f"{jiwer.wer(' '.join(texts[r]), ' '.join(texts[name])):.1%}"
        if terms:
            row["glossary hits"] = sum(count(t, texts[name]) for t in nterms)
        rows.append(row)

    cols = list(rows[0].keys())
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    if terms:
        names = [r["name"] for r in rows]
        lines += ["", "Per-term hits:", "", "| term | " + " | ".join(names) + " |",
                  "|" + "---|" * (len(names) + 1)]
        for t, nt in zip(terms, nterms):
            lines.append(f"| {t} | " + " | ".join(str(count(nt, texts[n])) for n in names) + " |")
    md = "\n".join(lines) + "\n"
    print(md)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
