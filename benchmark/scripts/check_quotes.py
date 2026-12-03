#!/usr/bin/env python3
"""For every ﴿verse﴾ and «quote» in transcript A, find its best match in transcript B (normalised).
Usage: python benchmark/scripts/check_quotes.py A.md B.md OUT.json"""
import json, re, sys
from pathlib import Path
from rapidfuzz import fuzz
sys.path.insert(0, str(Path(__file__).parent))
from compare_transcripts import norm

a = Path(sys.argv[1]).read_text(encoding="utf-8")
b = norm(Path(sys.argv[2]).read_text(encoding="utf-8")).split()
out = []
for kind, pat in (("verse", r"﴿(.+?)﴾"), ("quote", r"«(.+?)»")):
    for m in re.finditer(pat, a):
        q = norm(m.group(1)).split()
        if len(q) < 4:
            continue
        n, best = len(q), (0, 0)
        for i in range(0, max(1, len(b) - n + 1)):
            s = fuzz.ratio(" ".join(q), " ".join(b[i:i + n]))
            if s > best[0]:
                best = (s, i)
        s, i = best
        out.append({"kind": kind, "words": n, "score": round(s, 1),
                    "A": " ".join(q), "B": " ".join(b[i:i + n])})
Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=2))
for r in out:
    if r["kind"] == "verse":
        print(f'{r["score"]:5.1f} {r["words"]:3d}w  A: {r["A"]}\n               B: {r["B"]}')
v = [r for r in out if r["kind"] == "verse"]; q = [r for r in out if r["kind"] == "quote"]
print(f"verses {len(v)}: >=90 {sum(r['score']>=90 for r in v)}, 70-90 {sum(70<=r['score']<90 for r in v)}, <70 {sum(r['score']<70 for r in v)}")
print(f"quotes {len(q)}: >=90 {sum(r['score']>=90 for r in q)}, 70-90 {sum(70<=r['score']<90 for r in q)}, <70 {sum(r['score']<70 for r in q)}")
