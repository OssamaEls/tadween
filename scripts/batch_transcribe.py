"""Gemini Batch API: send many audios in one job, at half price. Used by watch.py."""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import CFG  # noqa: E402
from transcribe import API, env, gemini_upload, http, single_prompt, strip_fence  # noqa: E402

MODEL = CFG["cloud"]["model"]
PRICE_IN, PRICE_OUT = CFG["cloud"]["price_in"], CFG["cloud"]["price_out"]  # USD per 1M tokens; output includes thinking


def auth():
    return {"x-goog-api-key": env("GEMINI_API_KEY")}


def upload_bytes(data: bytes, mime, display):
    h, _ = http("POST", f"{API}/upload/v1beta/files",
                {**auth(), "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                 "X-Goog-Upload-Header-Content-Length": str(len(data)),
                 "X-Goog-Upload-Header-Content-Type": mime},
                body={"file": {"display_name": display}})
    _, b = http("POST", h["X-Goog-Upload-URL"],
                {**auth(), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize",
                 "Content-Length": str(len(data))}, body=data, timeout=600)
    return json.loads(b)["file"]


def get_batch(name):
    _, b = http("GET", f"{API}/v1beta/{name}", auth())
    return json.loads(b)


def find(d, *keys):
    """First value found under any of the dotted paths (the docs show two response shapes)."""
    for k in keys:
        v = d
        for part in k.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v is not None:
            return v


def submit_requests(items, display_name, jobs_dir, model=MODEL, extra=None):
    """items: [(key, audio_path, context, upload_cache_path)]. Uploads audio, creates one batch job,
    saves jobs_dir/<id>.json (+ .requests.jsonl) and returns that state dict."""
    lines = []
    for k, audio, ctx, cache in items:
        f = gemini_upload(Path(audio), auth(), Path(cache))
        lines.append({"key": k, "request": {"contents": [{"role": "user", "parts": [
            {"file_data": {"mime_type": f["mime"], "file_uri": f["uri"]}},
            {"text": single_prompt(ctx)}]}]}})
    data = "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lines).encode()
    f = upload_bytes(data, "application/jsonl", "requests.jsonl")
    print(f"requests uploaded as {f['name']} ({len(lines)} items)")
    _, b = http("POST", f"{API}/v1beta/models/{model}:batchGenerateContent", auth(), body={
        "batch": {"display_name": display_name, "input_config": {"file_name": f["name"]}}})
    r = json.loads(b)
    jobs_dir = Path(jobs_dir)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    state = {"name": r["name"], "model": model, "lectures": [k for k, *_ in items], "submitted_at": time.time(),
             "requests_file": f["name"], "create_response": r, **(extra or {})}
    p = jobs_dir / (r["name"].split("/")[-1] + ".json")
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    (jobs_dir / (p.stem + ".requests.jsonl")).write_bytes(data)
    print(f"created {r['name']} -> {p}")
    return state


def fetch_responses(name, save_to=None):
    """Download a finished job's results: {key: {"text", "finish", "usage", "cost", "raw"}}.
    Returns None while the job is not finished; raises RuntimeError if it failed."""
    r = get_batch(name)
    state, _ = summary(r)
    if not (state or "").endswith(("SUCCEEDED", "FAILED", "CANCELLED", "EXPIRED")):
        return None
    if not state.endswith("SUCCEEDED"):
        raise RuntimeError(f"{name} ended {state}: {json.dumps(r)[:1000]}")
    rf = find(r, "response.responsesFile", "metadata.output.responsesFile", "dest.fileName",
              "output.responsesFile")
    if not rf:
        raise RuntimeError("no responses file in batch status: " + json.dumps(r)[:2000])
    _, b = http("GET", f"{API}/download/v1beta/{rf}:download?alt=media", auth(), timeout=600)
    if save_to:
        Path(save_to).write_bytes(b)
    out = {}
    for line in (l for l in b.decode().splitlines() if l.strip()):
        e = json.loads(line)
        resp = e.get("response")
        if not resp:
            out[e.get("key")] = {"text": "", "finish": "ERROR", "usage": {}, "cost": 0.0, "raw": e}
            continue
        cand = (resp.get("candidates") or [{}])[0]
        text = "".join(pt.get("text", "") for pt in cand.get("content", {}).get("parts", []) if not pt.get("thought"))
        u = resp.get("usageMetadata", {})
        cost = (u.get("promptTokenCount", 0) * PRICE_IN
                + (u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)) * PRICE_OUT) / 1e6
        out[e.get("key")] = {"text": strip_fence(text) if text.strip() else "", "finish": cand.get("finishReason"),
                             "usage": u, "cost": cost, "raw": e}
    return out


def summary(r):
    state = find(r, "metadata.state", "state")
    stats = find(r, "metadata.batchStats", "batchStats") or {}
    return state, stats


def strip_styling(md):
    md = re.sub(r"</?span[^>]*>", "", md)
    md = re.sub(r"\*\*(.+?)\*\*", r"\1", md, flags=re.S)
    md = re.sub(r"(?<![*\w])\*(?!\s)([^*\n]+?)\*(?!\*)", r"\1", md)
    return md
