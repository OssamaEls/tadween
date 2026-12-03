#!/usr/bin/env python3
"""Transcribe a long recording with a local speech model other than Jais-ASR.

Engines:
    whisper  Whisper large-v3 (transformers). Takes a glossary as its initial prompt (prompt_ids),
             which targets the rare-name weakness. Any Whisper fine-tune works via --model.
    cohere   Cohere Transcribe Arabic 07-2026 (2B, transformers-native). No prompt input.
    omni     Qwen3-Omni-30B-A3B through the local llama-server (OpenAI-compatible, audio in).
             The glossary goes in the system prompt.

The live service uses only cohere; the others are for the benchmark.

Usage (with requirements-asr.txt installed):
    python scripts/local_asr_transcribe.py ENGINE AUDIO OUT_DIR [--glossary benchmark/glossary.txt]
        [--model PATH_OR_ID] [--min-chunk 18] [--max-chunk 28] [--batch 8] [--limit N]

Output (same layout as benchmark/scripts/jais_asr_transcribe.py):
    segments.jsonl   one JSON object per chunk: start, end, text, language, refused, truncated
    transcript.txt   "[hh:mm:ss] text" per chunk (raw)
    transcript.md    plain text, one paragraph per chunk
    run.json         settings, timings
"""
import argparse
import base64
import io
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# also sets the ROCm env vars (MIOPEN_FIND_MODE=FAST, ...) before torch is imported
from audio_utils import SR, load_mono_16k, split_on_silence, ts  # noqa: E402

import soundfile as sf  # noqa: E402

DEFAULT_MODEL = {
    "whisper": "openai/whisper-large-v3",
    "cohere": "CohereLabs/cohere-transcribe-arabic-07-2026",
    "omni": "qwen3-omni-30b-a3b-instruct",  # llama-server preset name
}


def read_glossary(path):
    if not path:
        return []
    return [l.strip() for l in Path(path).read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.lstrip().startswith("#")]


# ---------------------------------------------------------------- whisper
class WhisperEngine:
    def __init__(self, args, glossary):
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        self.torch = torch
        self.proc = WhisperProcessor.from_pretrained(args.model)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            args.model, dtype=torch.float16).to(args.device).eval()
        self.prompt_text = ""
        self.prompt_ids = None
        if glossary:
            # Whisper conditions on "previous text"; a comma list of names is the usual trick.
            self.prompt_text = "، ".join(glossary) + "."
            ids = self.proc.get_prompt_ids(self.prompt_text, return_tensors="pt")
            if len(ids) > 220:  # decoder context is 448; keep room for the chunk's own text
                raise SystemExit(f"glossary prompt is {len(ids)} tokens; Whisper allows ~220. Shorten it.")
            self.prompt_ids = ids.to(args.device)
        self.max_new = min(args.max_new_tokens, 440 - (len(self.prompt_ids) if self.prompt_ids is not None else 0))
        self.args = args

    def run(self, wavs):
        torch = self.torch
        feats = self.proc.feature_extractor(wavs, sampling_rate=SR, return_tensors="pt")
        x = feats.input_features.to(self.args.device, dtype=torch.float16)
        kw = dict(language="ar", task="transcribe", do_sample=False, num_beams=1,
                  max_new_tokens=self.max_new, return_dict_in_generate=False)
        if self.prompt_ids is not None:
            kw["prompt_ids"] = self.prompt_ids
        with torch.inference_mode():
            out = self.model.generate(x, **kw)
        texts = self.proc.batch_decode(out, skip_special_tokens=True)
        res = []
        for t, seq in zip(texts, out):
            t = t.strip()
            # depending on the transformers version the prompt may be echoed in front
            if self.prompt_text and t.startswith(self.prompt_text):
                t = t[len(self.prompt_text):].strip()
            n_tok = int((seq != self.proc.tokenizer.pad_token_id).sum())
            res.append({"text": t, "language": "ar", "refused": False,
                        "truncated": n_tok >= self.max_new})
        return res


# ---------------------------------------------------------------- cohere
class CohereEngine:
    def __init__(self, args, glossary):
        import torch
        from transformers import AutoProcessor, CohereAsrForConditionalGeneration
        if glossary:
            print("note: Cohere Transcribe has no prompt input; --glossary is ignored", flush=True)
        self.torch = torch
        self.proc = AutoProcessor.from_pretrained(args.model)
        # explicit device: device_map="auto" queries GPU memory, which segfaults on ROCm/gfx1151
        self.model = CohereAsrForConditionalGeneration.from_pretrained(
            args.model, dtype=torch.bfloat16).to(args.device).eval()
        self.args = args
        self.batched = True

    def _gen(self, wavs):
        inputs = self.proc(wavs if len(wavs) > 1 else wavs[0], sampling_rate=SR,
                           return_tensors="pt", language="ar")
        inputs.to(self.model.device, dtype=self.model.dtype)
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, do_sample=False, max_new_tokens=self.args.max_new_tokens)
        texts = self.proc.decode(out, skip_special_tokens=True)
        if isinstance(texts, str):
            texts = [texts]
        n_tok = [(int((s != self.proc.tokenizer.pad_token_id).sum())) for s in out]
        return [{"text": t.strip(), "language": "ar", "refused": False,
                 "truncated": n >= self.args.max_new_tokens} for t, n in zip(texts, n_tok)]

    def run(self, wavs):
        if self.batched:
            try:
                res = self._gen(wavs)
                if len(res) == len(wavs):
                    return res
            except Exception as e:  # noqa: BLE001
                print(f"batched call failed ({type(e).__name__}: {e}); falling back to one chunk at a time",
                      flush=True)
            self.batched = False
        return [self._gen([w])[0] for w in wavs]


# ---------------------------------------------------------------- omni (llama-server)
OMNI_SYSTEM = (
    "You are a speech-to-text engine for Arabic Islamic lectures (fusha with some colloquial speech). "
    "Transcribe the audio verbatim in Arabic script: every word that is spoken, in order, including "
    "repetitions. Do not translate, summarise, correct, explain or add anything. No timestamps, no "
    "Markdown, no tashkeel except inside Qur'anic verses. Output only the transcript."
)


class OmniEngine:
    def __init__(self, args, glossary):
        self.args = args
        self.system = OMNI_SYSTEM
        if glossary:
            self.system += ("\n\nNames and book titles that occur in this lecture series "
                            "(spell them like this when you hear them):\n" + "، ".join(glossary))

    def _one(self, wav):
        buf = io.BytesIO()
        sf.write(buf, wav, SR, format="WAV", subtype="PCM_16")
        body = {
            "model": self.args.model,
            "temperature": 0,
            "max_tokens": self.args.max_new_tokens,
            "messages": [
                {"role": "system", "content": self.system},
                {"role": "user", "content": [
                    {"type": "input_audio", "input_audio": {
                        "data": base64.b64encode(buf.getvalue()).decode(), "format": "wav"}},
                    {"type": "text", "text": "Transcribe this audio."},
                ]},
            ],
        }
        req = urllib.request.Request(self.args.server.rstrip("/") + "/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=900) as r:
                    d = json.load(r)
                break
            except Exception as e:  # noqa: BLE001  (first call also waits for the model to load)
                if attempt == 2:
                    raise
                print(f"request failed ({e}); retrying", flush=True)
                time.sleep(10)
        ch = d["choices"][0]
        return {"text": (ch["message"].get("content") or "").strip(), "language": "ar",
                "refused": False, "truncated": ch.get("finish_reason") == "length"}

    def run(self, wavs):
        # match --parallel to llama-server's slots
        with ThreadPoolExecutor(max_workers=self.args.parallel) as ex:
            return list(ex.map(self._one, wavs))


def peak_gpu_gb():
    torch = sys.modules.get("torch")
    return round(torch.cuda.max_memory_reserved() / 1e9, 2) if torch and torch.cuda.is_available() else None


ENGINES = {"whisper": WhisperEngine, "cohere": CohereEngine, "omni": OmniEngine}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine", choices=ENGINES)
    ap.add_argument("audio")
    ap.add_argument("out_dir")
    ap.add_argument("--model", default=None, help="local dir / HF id (whisper, cohere) or llama-server preset (omni)")
    ap.add_argument("--glossary", default=None, help="one name/book per line (whisper, omni)")
    ap.add_argument("--min-chunk", type=float, default=18.0)
    # Whisper's window is 30 s; stay under it so no chunk is cut off
    ap.add_argument("--max-chunk", type=float, default=28.0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--max-new-tokens", type=int, default=400)
    ap.add_argument("--device", default="cuda", help="cuda (NVIDIA or AMD ROCm) or cpu")
    ap.add_argument("--server", default="http://127.0.0.1:8080/v1", help="omni: llama-server base URL")
    ap.add_argument("--parallel", type=int, default=2, help="omni: concurrent requests")
    ap.add_argument("--limit", type=int, default=0, help="only the first N chunks (testing)")
    args = ap.parse_args()
    args.model = args.model or DEFAULT_MODEL[args.engine]
    if args.engine == "whisper" and args.max_chunk > 30:
        ap.error("Whisper sees at most 30 s per chunk; use --max-chunk <= 30")

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    glossary = read_glossary(args.glossary)

    t0 = time.time()
    audio = load_mono_16k(args.audio)
    chunks = split_on_silence(audio, args.min_chunk, args.max_chunk)
    if args.limit:
        chunks = chunks[: args.limit]
    print(f"audio {len(audio) / SR / 60:.1f} min -> {len(chunks)} chunks", flush=True)

    engine = ENGINES[args.engine](args, glossary)
    t_load = time.time() - t0
    print(f"{args.engine} ready in {t_load:.0f}s ({args.model})", flush=True)

    results = []
    t1 = time.time()
    with open(out / "segments.jsonl", "w", encoding="utf-8") as seg_f:
        for b in range(0, len(chunks), args.batch):
            batch = chunks[b: b + args.batch]
            for (s, e), r in zip(batch, engine.run([audio[s:e] for s, e in batch])):
                rec = {"start": round(s / SR, 2), "end": round(e / SR, 2), **r}
                results.append(rec)
                seg_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            seg_f.flush()
            el = time.time() - t1
            print(f"{b + len(batch)}/{len(chunks)} chunks, {el:.0f}s elapsed, "
                  f"RTF {el / (batch[-1][1] / SR):.3f}", flush=True)
    t_asr = time.time() - t1

    with open(out / "transcript.txt", "w", encoding="utf-8") as f:
        for r in results:
            flag = " [TRUNCATED]" if r["truncated"] else ""
            f.write(f"[{ts(r['start'])}]{flag} {r['text']}\n")
    with open(out / "transcript.md", "w", encoding="utf-8") as f:
        f.write("\n\n".join(r["text"] for r in results if r["text"]) + "\n")
    audio_s = chunks[-1][1] / SR
    run = {
        "engine": args.engine, "model": args.model, "glossary": args.glossary,
        "glossary_terms": len(glossary), "chunks": len(chunks),
        "min_chunk": args.min_chunk, "max_chunk": args.max_chunk, "batch": args.batch, "device": args.device, "peak_gpu_gb": peak_gpu_gb(),
        "audio_seconds": round(audio_s, 1), "load_seconds": round(t_load, 1),
        "asr_seconds": round(t_asr, 1), "rtf": round(t_asr / audio_s, 4),
        "empty": sum(not r["text"] for r in results),
        "truncated": sum(r["truncated"] for r in results),
        "words": sum(len(r["text"].split()) for r in results),
    }
    (out / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2))
    print(json.dumps(run, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
