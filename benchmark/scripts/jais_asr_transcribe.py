#!/usr/bin/env python3
"""Transcribe a long recording with Jais-ASR (IFM/Jais-ASR), chunked at quiet points.

Usage (with requirements-asr.txt installed):
    python benchmark/scripts/jais_asr_transcribe.py AUDIO OUT_DIR [--diacritics] [--language msa]
        [--min-chunk 18] [--max-chunk 30] [--batch 8]

Writes to OUT_DIR:
    segments.jsonl   one JSON object per chunk: start, end, text, language, refused, truncated
    transcript.txt   "[hh:mm:ss] text" per chunk (raw, unedited)
    transcript.md    plain text, one paragraph per chunk (no edits, for diffing)
    run.json         settings, timings
"""
import argparse
import json
import time

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from audio_utils import SR, load_mono_16k, split_on_silence, ts  # noqa: E402  (sets ROCm vars before torch)

import torch  # noqa: E402
from transformers import AutoModelForCausalLM, AutoProcessor  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("out_dir")
    ap.add_argument("--model", default="IFM/Jais-ASR")
    ap.add_argument("--diacritics", action="store_true")
    ap.add_argument("--language", default=None, help="e.g. msa, ar, SA (generation-time pin)")
    ap.add_argument("--min-chunk", type=float, default=18.0)
    ap.add_argument("--max-chunk", type=float, default=30.0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--max-new-tokens", type=int, default=400)
    ap.add_argument("--device", default="cuda", help="cuda (ROCm GPU) or cpu")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0, help="only the first N chunks (testing)")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    audio = load_mono_16k(args.audio)
    chunks = split_on_silence(audio, args.min_chunk, args.max_chunk)
    if args.limit:
        chunks = chunks[: args.limit]
    print(f"audio {len(audio) / SR / 60:.1f} min -> {len(chunks)} chunks", flush=True)

    processor = AutoProcessor.from_pretrained(args.model, trust_remote_code=True)
    processor.tokenizer.padding_side = "left"
    if args.threads:
        torch.set_num_threads(args.threads)
    # explicit device: device_map="auto" queries GPU memory, which segfaults on ROCm/gfx1151
    model = AutoModelForCausalLM.from_pretrained(
        args.model, trust_remote_code=True, dtype=torch.bfloat16
    ).to(args.device).eval()
    t_load = time.time() - t0
    print(f"model loaded in {t_load:.0f}s on {model.device}", flush=True)

    tmpl_kwargs = {"diacritics": True} if args.diacritics else {}
    prompt = processor.tokenizer.apply_chat_template(
        [{"role": "user", "content": [{"type": "audio"}]}],
        tokenize=False, add_generation_prompt=True, **tmpl_kwargs,
    )
    gen_kwargs = {"do_sample": False, "max_new_tokens": args.max_new_tokens}
    if args.language:
        gen_kwargs["language"] = args.language

    seg_f = open(out / "segments.jsonl", "w", encoding="utf-8")
    results = []
    t1 = time.time()
    for b in range(0, len(chunks), args.batch):
        batch = chunks[b : b + args.batch]
        wavs = [audio[s:e] for s, e in batch]
        inputs = processor(
            text=[prompt] * len(wavs), audio=wavs, sampling_rate=SR,
            padding=True, return_tensors="pt",
        ).to(model.device)
        with torch.inference_mode():
            output = model.generate(**inputs, **gen_kwargs)
        decoded = processor.post_process_transcription(
            output, input_lengths=inputs["input_ids"].shape[1]
        )
        for (s, e), r in zip(batch, decoded):
            rec = {
                "start": round(s / SR, 2), "end": round(e / SR, 2), "text": r.text,
                "language": r.language, "refused": bool(r.refused),
                "truncated": bool(getattr(r, "truncated", False)),
            }
            results.append(rec)
            seg_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        seg_f.flush()
        done = b + len(batch)
        el = time.time() - t1
        print(f"{done}/{len(chunks)} chunks, {el:.0f}s elapsed, "
              f"RTF {el / (batch[-1][1] / SR):.3f}", flush=True)
    seg_f.close()
    t_asr = time.time() - t1

    with open(out / "transcript.txt", "w", encoding="utf-8") as f:
        for r in results:
            flag = " [REFUSED]" if r["refused"] else (" [TRUNCATED]" if r["truncated"] else "")
            f.write(f"[{ts(r['start'])}]{flag} {r['text']}\n")
    with open(out / "transcript.md", "w", encoding="utf-8") as f:
        f.write("\n\n".join(r["text"] for r in results if r["text"]) + "\n")
    audio_s = len(audio) / SR if not args.limit else chunks[-1][1] / SR
    run = {
        "model": args.model, "diacritics": args.diacritics, "language": args.language,
        "chunks": len(chunks), "min_chunk": args.min_chunk, "max_chunk": args.max_chunk,
        "batch": args.batch, "audio_seconds": round(audio_s, 1),
        "load_seconds": round(t_load, 1), "asr_seconds": round(t_asr, 1),
        "rtf": round(t_asr / audio_s, 4), "device": str(model.device),
        "torch": torch.__version__,
        "languages": {l: sum(r["language"] == l for r in results)
                      for l in {r["language"] for r in results}},
        "refused": sum(r["refused"] for r in results),
        "truncated": sum(r["truncated"] for r in results),
    }
    (out / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2))
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
