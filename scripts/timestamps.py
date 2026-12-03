#!/usr/bin/env python3
"""Add hidden audio timestamps to a Gemini Markdown transcript, using local ASR segments.

Gemini gives no timestamps; local ASR (Cohere, ~20 s segments with start/end) does. The two texts
are aligned word by word on normalised keys (textalign.key), and every block of the Markdown
(heading, paragraph, list item, blockquote) gets an HTML comment just before it:

    <!-- ⏱ 00:12:34 -->

Comments are invisible in the PDF and in rendered Markdown, but visible to whoever edits the file.
Paragraphs longer than --split seconds also get inline markers at sentence ends.

Usage:
  scripts/timestamps.py MD SEGMENTS_JSONL [-o OUT] [--label تتمة] [--split 60] [--every 45]
"""
import argparse
import bisect
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from textalign import key, fmt_ts  # noqa: E402

MARK_RE = re.compile(r"<!--\s*⏱[^>]*-->")
HEADING = re.compile(r"^\s*#{1,6}\s")
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s")
QUOTE = re.compile(r"^\s*>")
SENT_END = re.compile(r"[.!؟?:…]$")


def asr_words(segments_path):
    """[(key, time)] for every ASR word, time interpolated linearly inside its segment."""
    out = []
    for line in Path(segments_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        s = json.loads(line)
        ks = [k for k in (key(t) for t in s.get("text", "").split()) if k]
        n = max(len(ks), 1)
        for i, k in enumerate(ks):
            out.append((k, s["start"] + (s["end"] - s["start"]) * i / n))
    return out


def strip_markup(tok):
    return re.sub(r"<[^>]+>|\*+|`", "", tok)


def word_times(md_keys, asr):
    """Time for each Markdown word: exact for aligned words, interpolated between them otherwise."""
    akeys = [k for k, _ in asr]
    sm = difflib.SequenceMatcher(None, md_keys, akeys, autojunk=False)
    anchors = {}  # md index -> time
    for a, b, size in sm.get_matching_blocks():
        for d in range(size):
            anchors[a + d] = asr[b + d][1]
    if not anchors:
        sys.exit("no words matched between the Markdown and the ASR segments")
    idx = sorted(anchors)
    times = []
    for i in range(len(md_keys)):
        if i in anchors:
            times.append(anchors[i])
            continue
        p = bisect.bisect_left(idx, i)
        lo = idx[p - 1] if p > 0 else None
        hi = idx[p] if p < len(idx) else None
        if lo is None:
            times.append(anchors[hi])
        elif hi is None:
            times.append(anchors[lo])
        else:
            f = (i - lo) / (hi - lo)
            times.append(anchors[lo] + f * (anchors[hi] - anchors[lo]))
    return times, len(anchors)


def add_timestamps(md, segments_path, label="", split=60.0, every=45.0):
    """Return (md_with_markers, stats)."""
    md = MARK_RE.sub("", md)  # idempotent: drop old markers
    lines = [l.rstrip() for l in md.split("\n")]
    asr = asr_words(segments_path)

    # body words (headings excluded: they are the model's own titles, not speech)
    toks = []  # (line_no, token_index_in_line, key)
    for ln, line in enumerate(lines):
        if HEADING.match(line):
            continue
        for ti, t in enumerate(line.split()):
            k = key(strip_markup(t))
            if k:
                toks.append((ln, ti, k))
    times, matched = word_times([k for _, _, k in toks], asr)

    first_word = {}  # line -> index into toks
    for i, (ln, _, _) in enumerate(toks):
        first_word.setdefault(ln, i)

    def mark(t):
        return f"<!-- ⏱ {label + ' ' if label else ''}{fmt_ts(t)} -->"

    def block_start(ln):
        line = lines[ln]
        if not line.strip() or MARK_RE.fullmatch(line.strip()):
            return False
        prev = lines[ln - 1] if ln > 0 else ""
        if not prev.strip() or HEADING.match(line) or LIST_ITEM.match(line) or HEADING.match(prev):
            return True
        return bool(QUOTE.match(line)) != bool(QUOTE.match(prev))

    def time_at_or_after(ln):
        for l2 in range(ln, len(lines)):
            if l2 in first_word:
                return times[first_word[l2]]
        return times[-1]

    out, n_marks = [], 0
    word_i = 0
    for ln, line in enumerate(lines):
        if block_start(ln):
            out.append(mark(time_at_or_after(ln)))
            n_marks += 1
        if ln in first_word and not HEADING.match(line):
            # inline markers inside long paragraphs, at sentence ends
            parts = line.split(" ")
            start = times[first_word[ln]]
            nxt = [i for i in range(first_word[ln], len(toks)) if toks[i][0] == ln]
            end = times[nxt[-1]]
            if end - start > split:
                last = start
                tok_time = {toks[i][1]: times[i] for i in nxt}
                ti_words = [t for t in parts if t]
                rebuilt, wi = [], 0
                for p in parts:
                    rebuilt.append(p)
                    if not p:
                        continue
                    t_here = tok_time.get(wi)
                    wi += 1
                    if (t_here is not None and SENT_END.search(strip_markup(p))
                            and wi < len(ti_words) and t_here - last >= every):
                        nt = tok_time.get(wi, t_here)
                        rebuilt.append(mark(nt))
                        last = nt
                        n_marks += 1
                line = " ".join(rebuilt)
        out.append(line)
    stats = {"md_words": len(toks), "asr_words": len(asr), "matched": matched,
             "match_rate": round(matched / max(len(toks), 1), 3), "markers": n_marks,
             "last_time": fmt_ts(times[-1]) if times else None}
    return "\n".join(out).rstrip() + "\n", stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("md")
    ap.add_argument("segments")
    ap.add_argument("-o", "--out", help="default: print to stdout")
    ap.add_argument("--label", default="", help="prefix inside markers, e.g. تتمة")
    ap.add_argument("--split", type=float, default=60.0, help="paragraphs longer than this get inline markers")
    ap.add_argument("--every", type=float, default=45.0, help="min seconds between inline markers")
    a = ap.parse_args()
    md, stats = add_timestamps(Path(a.md).read_text(encoding="utf-8"), a.segments, a.label, a.split, a.every)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)
    print(json.dumps(stats, ensure_ascii=False), file=sys.stderr)


if __name__ == "__main__":
    main()
