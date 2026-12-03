#!/usr/bin/env python3
"""Cloud pipeline: transcribe + format a lecture with a cloud model, then add emphasis.

Mirrors the two prompts that worked well in Google AI Studio:
  1. audio -> transcribe, then reformat into sections with headings and paragraphs (Markdown)
  2. text only -> add styling (font size, italic, bold) without re-transcribing

Usage:
  scripts/transcribe.py AUDIO OUT_DIR [--model gemini-4-hydrogen] [--step 1|2|all] [--single [--context TEXT]]
  (batch runs over many lectures: scripts/batch_transcribe.py)

Provider is picked from the model name:
  gemini-*  Gemini API; audio sent through the Files API          (.env: GEMINI_API_KEY)
  vendor/model  OpenRouter, e.g. qwen/qwen3.8-omni-flash             (.env: OPENROUTER_API_KEY)
OpenRouter gets the audio inline as base64 (< 8 MB in practice), so it is re-encoded
to mono 16 kHz AAC at the highest bitrate that fits (needs ffmpeg); cached as OUT_DIR/audio-inline.aac

Outputs in OUT_DIR:
  transcript.md            step 1
  transcript-emphasis.md   step 2
  raw/step{1,2}.json       full API responses (usage, finish reason)
  upload.json              Gemini Files API handle (re-used for 47 h, so re-runs don't re-upload)

Keys come from the environment or ./.env. Standard library only (+ ffmpeg for OpenRouter).
"""
import argparse, base64, difflib, json, mimetypes, os, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

API = "https://generativelanguage.googleapis.com"

PROMPT_1 = (
    "Transcribe this audio (an Arabic lecture) completely and accurately, without summarising "
    "or skipping anything. Leave out fillers and hesitation sounds (such as ااا، إممم), stutters "
    "and immediately repeated words, but otherwise keep the speaker's own wording. Then reformat the transcript into sections "
    "with headings and paragraphs in Markdown: one `#` title, `##` section headings, "
    "Qur'anic verses in ﴿ ﴾, and the quoted text of the book being explained as `>` blockquotes. "
    "When the speaker enumerates points, arguments or examples, use a numbered or bulleted list. "
    "Output only the Markdown document, no commentary."
)
PROMPT_2 = (
    "Add some styling in the paragraphs like font size, italic and bold for special highlights, "
    "do not retranscript. Keep every word exactly as it is; only add markup. "
    "Use **bold** for key statements and rulings, *italic* for book titles and terms, and for "
    "font size wrap a few especially important sentences in <span class=\"big\">…</span> "
    "(or <span class=\"small\">…</span> for asides). Output only the full Markdown document."
)
# One call instead of two (half the cost): transcription + structure + styling together.
PROMPT_SINGLE = (
    PROMPT_1.replace(" Output only the Markdown document, no commentary.", "")
    + " Then add styling for special highlights, as markup only (never change the wording): "
    "**bold** for key statements and rulings, *italic* for book titles and terms, and wrap a few "
    "especially important sentences in <span class=\"big\">…</span> (or <span class=\"small\">…</span> "
    "for asides). Output only the Markdown document, no commentary."
)


def single_prompt(context=""):
    return (context.strip() + "\n\n" if context.strip() else "") + PROMPT_SINGLE


def env(name):
    """Project .env first (so a stale key exported in ~/.bashrc can't shadow it), then the environment."""
    path = Path(__file__).resolve().parent.parent / ".env"
    val = None
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip().startswith(name + "="):
                val = line.split("=", 1)[1].strip().strip("\"'")  # last uncommented line wins, as in bash
    val = val or os.environ.get(name)
    if not val:
        sys.exit(f"{name} not set (.env or environment)")
    return val


RETRY_WAITS = [30, 60, 120, 240, 480, 600]  # seconds between attempts on 429/500/503/504


def http(method, url, headers, body=None, timeout=60):
    h = dict(headers)
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    for attempt, wait in enumerate(RETRY_WAITS + [None], 1):
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.headers, r.read()
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            daily = "PerDay" in msg  # daily free-tier quota: waiting minutes won't help
            if e.code not in (429, 500, 503, 504) or daily or wait is None:
                sys.exit(f"HTTP {e.code} {url}\n{msg[:2000]}")
            reason = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if wait is None:
                sys.exit(f"network error {url}: {e}")
            reason = str(e)
        print(f"  attempt {attempt} failed ({reason}); retrying in {wait}s", flush=True)
        time.sleep(wait)


def gemini_upload(audio: Path, auth, cache: Path):
    if cache.exists():
        info = json.loads(cache.read_text())
        if time.time() - info["uploaded_at"] < 47 * 3600 and info["size"] == audio.stat().st_size:
            _, b = http("GET", f"{API}/v1beta/{info['name']}", auth)
            if json.loads(b).get("state") == "ACTIVE":
                print(f"re-using upload {info['name']}")
                return info
    mime = mimetypes.guess_type(audio.name)[0] or "audio/mpeg"
    size = audio.stat().st_size
    print(f"uploading {audio.name} ({size/1e6:.1f} MB)…")
    hdr, _ = http("POST", f"{API}/upload/v1beta/files",
                  {**auth, "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                   "X-Goog-Upload-Header-Content-Length": str(size),
                   "X-Goog-Upload-Header-Content-Type": mime},
                  body={"file": {"display_name": "lecture" + audio.suffix}})
    up_url = hdr["X-Goog-Upload-URL"]
    _, b = http("POST", up_url,
                {**auth, "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize",
                 "Content-Length": str(size)}, body=audio.read_bytes(), timeout=600)
    f = json.loads(b)["file"]
    while f.get("state") == "PROCESSING":
        time.sleep(3)
        _, b = http("GET", f"{API}/v1beta/{f['name']}", auth)
        f = json.loads(b)
    if f.get("state") != "ACTIVE":
        sys.exit(f"upload failed: {f}")
    info = {"name": f["name"], "uri": f["uri"], "mime": f["mimeType"], "size": size,
            "uploaded_at": time.time()}
    cache.write_text(json.dumps(info, indent=2))
    return info


# --- providers ---------------------------------------------------------------
# A conversation is a list of {"role": "user"|"assistant", "parts": [{"text": str} | {"audio": Path}]}.
# Each provider call returns (text, cut_at_max_tokens, raw_response, usage_summary).

def gemini_call(model, convo, out: Path, effort=None):  # effort: not wired for Gemini yet
    auth = {"x-goog-api-key": env("GEMINI_API_KEY")}
    contents = []
    for m in convo:
        parts = []
        for p in m["parts"]:
            if "audio" in p:
                f = gemini_upload(p["audio"], auth, out / "upload.json")
                parts.append({"file_data": {"mime_type": f["mime"], "file_uri": f["uri"]}})
            else:
                parts.append({"text": p["text"]})
        contents.append({"role": "model" if m["role"] == "assistant" else "user", "parts": parts})
    _, b = http("POST", f"{API}/v1beta/models/{model}:generateContent", auth,
                body={"contents": contents}, timeout=1800)
    r = json.loads(b)
    cand = (r.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])
                   if not p.get("thought"))
    u = r.get("usageMetadata", {})
    usage = {"in": u.get("promptTokenCount"), "out": u.get("candidatesTokenCount"),
             "thinking": u.get("thoughtsTokenCount", 0), "finish": cand.get("finishReason")}
    return text, cand.get("finishReason") == "MAX_TOKENS", r, usage


# Through OpenRouter 8.18 MB of base64 passed and
# 8.64 MB was rejected as "The audio is empty" (tested 2026-11-27), so stay under 8 MB.
B64_LIMIT = 8_000_000


def inline_audio(audio: Path, out: Path):
    """Return (bytes, format) small enough to send as base64; re-encode with ffmpeg if needed."""
    if len(audio.read_bytes()) * 4 / 3 < B64_LIMIT * 0.97:
        return audio.read_bytes(), audio.suffix.lstrip(".").lower()
    small = out / "audio-inline.aac"
    if not small.exists() or small.stat().st_mtime < audio.stat().st_mtime:
        dur = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)]))
        # AAC overshoots its target bitrate by ~10%, so aim at 85% of the limit and step down if needed.
        kbps = min(int(B64_LIMIT * 0.85 * 3 / 4 * 8 / dur / 1000), 48)
        while True:
            if kbps < 12:
                sys.exit(f"{audio.name} is {dur/60:.0f} min: too long to send inline even at 12 kbps")
            print(f"re-encoding to mono 16 kHz AAC {kbps} kbps for inline upload ({dur/60:.1f} min)…")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-vn", "-ac", "1",
                            "-ar", "16000", "-c:a", "aac", "-b:a", f"{kbps}k", str(small)], check=True)
            if small.stat().st_size * 4 / 3 < B64_LIMIT * 0.97:
                break
            kbps -= 2
    data = small.read_bytes()
    if len(data) * 4 / 3 >= B64_LIMIT:
        sys.exit(f"{small} is still too large ({len(data)/1e6:.1f} MB)")
    return data, "aac"


def openrouter_call(model, convo, out: Path, effort=None):
    # OpenRouter wants plain base64 in input_audio.data; a data: URL is mistaken for a link upstream.
    # effort "none" turns thinking off; "low" barely helps on long inputs (35k thinking tokens on step 2)
    extra = ({"reasoning": {"enabled": False}} if effort == "none" else
             {"reasoning": {"effort": effort}} if effort else {})
    return openai_call(model, convo, out, "https://openrouter.ai/api/v1", env("OPENROUTER_API_KEY"), extra)


def openai_call(model, convo, out: Path, base, key, extra):
    """OpenAI-compatible chat completions with streaming."""
    auth = {"Authorization": "Bearer " + key}
    messages = []
    for m in convo:
        content = []
        for p in m["parts"]:
            if "audio" in p:
                data, fmt = inline_audio(p["audio"], out)
                b64 = base64.b64encode(data).decode()
                content.append({"type": "input_audio", "input_audio": {
                    "data": b64, "format": fmt}})
            else:
                content.append({"type": "text", "text": p["text"]})
        if m["role"] == "assistant":
            content = "".join(c["text"] for c in content)
        messages.append({"role": m["role"], "content": content})
    _, b = http("POST", f"{base}/chat/completions", auth, timeout=1800, body={
        "model": model, "messages": messages, **extra,
        "stream": True, "stream_options": {"include_usage": True}})
    text, finish, usage_raw, chunks = "", None, {}, 0
    for line in b.decode().splitlines():
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            continue
        ev = json.loads(line[5:])
        if ev.get("error"):  # errors after the stream started arrive as an event, with HTTP 200
            sys.exit(f"provider error mid-stream: {ev['error']}")
        chunks += 1
        for ch in ev.get("choices") or []:
            text += (ch.get("delta") or {}).get("content") or ""
            finish = ch.get("finish_reason") or finish
        usage_raw = ev.get("usage") or usage_raw
    det = usage_raw.get("completion_tokens_details") or {}
    usage = {"in": usage_raw.get("prompt_tokens"), "out": usage_raw.get("completion_tokens"),
             "thinking": det.get("reasoning_tokens", 0), "finish": finish,
             "in_details": usage_raw.get("prompt_tokens_details"), "cost": usage_raw.get("cost")}
    raw = {"chunks": chunks, "finish_reason": finish, "usage": usage_raw}
    return text, finish == "length", raw, usage


def provider(model):
    if "/" in model:
        return openrouter_call
    if model.startswith("gemini"):
        return gemini_call
    sys.exit(f"unknown provider for model {model!r} (expected gemini-* or vendor/model)")


def generate(model, convo, out: Path, raw_name, effort=None):
    """Call the model; if output is cut at the token limit, ask it to continue."""
    call, convo = provider(model), list(convo)
    text, responses = "", []
    for attempt in range(4):
        t0 = time.time()
        part, cut, raw, u = call(model, convo, out, effort)
        responses.append(raw)
        text += part
        print(f"  {time.time()-t0:.0f}s finish={u['finish']} in={u['in']} out={u['out']} "
              f"thinking={u['thinking']}" + (f" cost=${u['cost']:.4f}" if u.get("cost") is not None else "")
              + (f" in_details={u['in_details']}" if u.get("in_details") else ""))
        if not cut:
            break
        convo += [{"role": "assistant", "parts": [{"text": part}]},
                  {"role": "user", "parts": [{"text": "Continue exactly where you stopped, "
                                              "without repeating anything."}]}]
    raw_path = out / "raw" / raw_name
    raw_path.write_text(json.dumps(responses, ensure_ascii=False, indent=2))
    if not text.strip():
        sys.exit(f"empty response, see {raw_path}")
    return strip_fence(text)


def strip_fence(t):
    t = t.strip()
    m = re.match(r"^```(?:markdown|md)?\n(.*)\n```$", t, re.S)
    return (m.group(1) if m else t).strip() + "\n"


def words(md):
    md = re.sub(r"<[^>]+>", " ", md)
    md = re.sub(r"[#>*_`\-]+", " ", md)
    return re.findall(r"\w+", md)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--step", choices=["1", "2", "all"], default="all")
    ap.add_argument("--step2-effort", default="low",
                    help="reasoning for the styling step: none|minimal|low|medium|high, '' = model default "
                         "(OpenRouter/Qwen only)")
    ap.add_argument("--single", action="store_true",
                    help="one call: transcribe + format + style -> transcript-emphasis.md (no step 2)")
    ap.add_argument("--context", default="", help="one line about the lecture, prepended to the prompt")
    a = ap.parse_args()
    provider(a.model)
    (a.out / "raw").mkdir(parents=True, exist_ok=True)
    t1, t2 = a.out / "transcript.md", a.out / "transcript-emphasis.md"

    if a.single:
        print(f"single pass: transcribe + format + style ({a.model})")
        md = generate(a.model, [{"role": "user", "parts": [{"audio": a.audio},
                                                           {"text": single_prompt(a.context)}]}],
                      a.out, "single.json")
        t2.write_text(md)
        print(f"  -> {t2} ({len(words(md))} words)")
        return

    if a.step in ("1", "all"):
        print(f"step 1: transcribe + format ({a.model})")
        md = generate(a.model, [{"role": "user", "parts": [{"audio": a.audio}, {"text": PROMPT_1}]}],
                      a.out, "step1.json")
        t1.write_text(md)
        print(f"  -> {t1} ({len(words(md))} words)")

    if a.step in ("2", "all"):
        md = t1.read_text()
        print(f"step 2: add emphasis ({a.model})")
        # Same conversation as AI Studio, minus the audio: styling needs only the text,
        # and leaving the audio out removes the temptation to re-transcribe.
        styled = generate(a.model, [
            {"role": "user", "parts": [{"text": "[audio attached]\n\n" + PROMPT_1}]},
            {"role": "assistant", "parts": [{"text": md}]},
            {"role": "user", "parts": [{"text": PROMPT_2}]}], a.out, "step2.json",
            effort=a.step2_effort)
        t2.write_text(styled)
        w1, w2 = words(md), words(styled)
        sm = difflib.SequenceMatcher(None, w1, w2, autojunk=False)
        changed = sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")
        print(f"  -> {t2} ({len(w2)} words; {changed} words differ from step 1 = "
              f"{100*changed/max(len(w1),1):.1f}%)")
        if changed > 0.02 * len(w1):
            print("  WARNING: step 2 changed more than 2% of the words — check it re-transcribed nothing")


if __name__ == "__main__":
    main()
