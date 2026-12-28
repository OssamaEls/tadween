#!/usr/bin/env python3
"""Watch a Telegram channel: every new audio -> cloud transcript + local time marks -> md/pdf posted by a bot.

  python scripts/watch.py login                        log in to Telegram once; lists your channels
  python scripts/watch.py backfill --days 10 [--dry-run]   queue (or just list) the audios of the last N days
  python scripts/watch.py run                          process the queue, catch up, then listen (the service)
  python scripts/watch.py status                       show the queue
  python scripts/watch.py retry MSG_ID                 redo one item. It is transcribed (paid) and posted again.

Settings: config.toml. Secrets: .env. Run only ONE copy per target channel, or lessons are posted twice.

Rules:
- forwarded messages and non-audio posts are ignored;
- the title is the nearest plain-text post since the previous audio that has the title marker or shares
  a word with the audio's file name; if there is none, the file name itself;
- continuation: a reply to an audio, or an audio whose file name/title/caption has a continuation word
  (then it continues the previous audio). Continuations are merged into the parent's files; if the
  parent was already posted, the merged files are posted as a reply to it.
"""
import argparse
import asyncio
import json
import mimetypes
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from config import CFG, resolve  # noqa: E402
from transcribe import env  # noqa: E402

SOURCE = CFG["source"]["channel"]
SPEAKER = CFG["source"]["speaker"]
BASE = resolve(CFG["paths"]["data"])
JOBS = BASE / "batch"
DB = BASE / "state.db"
SESSION = resolve(CFG["paths"]["session"])
METHOD = CFG["cloud"]["method"]
MODEL = CFG["cloud"]["model"]
MODEL_DIR = MODEL.replace("/", "__")  # OpenRouter names contain a slash
SPEECH = CFG["speech"]
DEBOUNCE = CFG["waits"]["debounce"]          # s of quiet after the newest queued audio before a batch is submitted
POLL = CFG["waits"]["poll"]                  # s between batch status checks
CHILD_WAIT = CFG["waits"]["continuation"]    # a parent waits this long for its known continuations
_words = [w for w in CFG["titles"]["continuation_words"] if w]
CONT_RE = re.compile("|".join(map(re.escape, _words)) or r"(?!)")  # no words: match nothing


def log(*a):
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


# ---------------------------------------------------------------- state
def db(path=None):
    BASE.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path or DB)
    c.row_factory = sqlite3.Row
    c.executescript("""
    create table if not exists audio(
      msg_id integer primary key, date text, kind text, parent_id integer, title text,
      file_name text, duration integer, path text,
      asr integer default 0,          -- 0 pending, 1 done, 2 skipped, -1 failed
      gem text default '',            -- '' | submitted | done | failed
      gem_tries integer default 0, job text, cost real,
      post_id integer, error text, created real, updated real);
    create table if not exists kv(k text primary key, v text);
    """)
    return c


def kv_get(c, k, default=None):
    r = c.execute("select v from kv where k=?", (k,)).fetchone()
    return r[0] if r else default


def kv_set(c, k, v):
    c.execute("insert or replace into kv values(?,?)", (k, str(v)))
    c.commit()


def upd(c, msg_id, **f):
    f["updated"] = time.time()
    c.execute(f"update audio set {', '.join(k + '=?' for k in f)} where msg_id=?", (*f.values(), msg_id))
    c.commit()


def link(msg_id):
    return f"https://t.me/{SOURCE}/{msg_id}"


# ---------------------------------------------------------------- telegram (user side, read only)
def user_client():
    from telethon import TelegramClient
    SESSION.parent.mkdir(parents=True, exist_ok=True)
    return TelegramClient(str(SESSION), int(env("TG_API_ID")), env("TG_API_HASH"))


async def start_user(client):
    """Log in as a *user* (phone number). A bot session can't read other people's channels."""
    await client.start(phone=lambda: input("your phone number, international format (e.g. +9665…), NOT the bot token: "))
    me = await client.get_me()
    if me.bot:
        await client.log_out()  # also deletes the session file
        sys.exit(f"that session is the bot @{me.username}; the reader must be your own account. "
                 "Run `login` again and enter your phone number.")
    return me


def is_audio(m):
    if m is None or not m.file or getattr(m, "action", None):
        return False
    return bool(m.audio or m.voice or (m.file.mime_type or "").startswith("audio/"))


def clean_title(text):
    t = re.sub(r"\s+", " ", text.replace(CFG["titles"]["marker"] or "\0", " ")).strip()
    return t[:200]


def name_title(f):
    """Title from the audio's file name (tag title if there is none), or '' if neither exists."""
    stem = re.sub(r"[\u200e\u200f\u2066-\u2069\u202a-\u202e]", "", Path(f.name or "").stem)
    return clean_title(stem.replace("_", " ")) or clean_title(f.title or "")


def title_words(text):
    """Normalised Arabic words that can link a title to a file name (no numbers, no particles like من/في)."""
    from textalign import key
    return {k for k in map(key, re.findall(r"[^\W_]+", text)) if re.fullmatch(r"[\u0621-\u064a]{3,}", k)}


def is_title(text, name):
    """A text post is the audio's title if it has the marker or shares a word with the file name.
    A file name without Arabic words (AUD-2026.m4a) gives nothing to compare, so the post is accepted."""
    marker, want = CFG["titles"]["marker"], title_words(name)
    return bool(marker and marker in text) or not want or bool(want & title_words(text))


async def find_title(client, m):
    """Nearest plain-text post before m that is_title() accepts, stopping at the previous audio."""
    name = name_title(m.file)
    async for p in client.iter_messages(SOURCE, max_id=m.id, limit=8):
        if is_audio(p) and not p.fwd_from:
            return None
        if p.fwd_from or getattr(p, "action", None):
            continue
        if p.media is None and p.message and "http" not in p.message:
            if is_title(p.message, name):
                return clean_title(p.message)
            log(f"title of {m.id}: skipped unrelated post {p.id}")
    return None


async def previous_audio(client, m):
    async for p in client.iter_messages(SOURCE, max_id=m.id, limit=40):
        if is_audio(p) and not p.fwd_from:
            return p
    return None


async def classify(client, c, m, depth=0, download=True):
    """-> dict for the audio row, or None if the message is not ours. May queue the parent first."""
    if not is_audio(m) or m.fwd_from:
        return None
    f = m.file
    names = " ".join(x for x in (f.name, f.title, getattr(f, "performer", None), m.message) if x)
    parent = None
    if m.reply_to and m.reply_to.reply_to_msg_id:
        r = await client.get_messages(SOURCE, ids=m.reply_to.reply_to_msg_id)
        if is_audio(r) and not r.fwd_from:
            parent = r
    if parent is None and CONT_RE.search(names):
        parent = await previous_audio(client, m)
    row = {"msg_id": m.id, "date": m.date.isoformat(), "file_name": f.name or "", "duration": int(f.duration or 0),
           "kind": "lecture", "parent_id": None, "title": None}
    if parent is not None:
        prow = c.execute("select * from audio where msg_id=?", (parent.id,)).fetchone()
        if prow is None and depth < 3:
            pr = await classify(client, c, parent, depth + 1, download)
            if pr:
                await queue(client, c, parent, pr, download)
            prow = c.execute("select * from audio where msg_id=?", (parent.id,)).fetchone()
        if prow is not None:
            root = prow["parent_id"] if prow["kind"] == "cont" else prow["msg_id"]
            rootrow = c.execute("select title from audio where msg_id=?", (root,)).fetchone()
            row.update(kind="cont", parent_id=root, title=f"{rootrow['title']} — تتمة")
    if row["title"] is None:
        row["title"] = (await find_title(client, m)) or name_title(f) or f"audio {m.id}"
    return row


async def queue(client, c, m, row, download=True):
    if c.execute("select 1 from audio where msg_id=?", (m.id,)).fetchone():
        return
    d = BASE / str(m.id)
    path = ""
    if download:
        d.mkdir(parents=True, exist_ok=True)
        ext = Path(m.file.name or "").suffix or mimetypes.guess_extension(m.file.mime_type or "") or ".ogg"
        src = d / f"audio{ext}"
        if not src.exists():
            log(f"downloading {m.id} ({(m.file.size or 0)/1e6:.1f} MB)")
            await client.download_media(m, file=str(src))
        mp3 = d / "audio.mp3"
        if src.suffix.lower() != ".mp3" and not mp3.exists():
            await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vn",
                                                     "-ac", "1", "-b:a", "64k", str(mp3)], check=True)
        path = str(mp3 if src.suffix.lower() != ".mp3" else src)
    meta = {**row, "link": link(m.id), "parent_link": link(row["parent_id"]) if row["parent_id"] else None,
            "speaker": SPEAKER, "channel": SOURCE}
    if download:
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    c.execute("insert into audio(msg_id,date,kind,parent_id,title,file_name,duration,path,created,updated) "
              "values(?,?,?,?,?,?,?,?,?,?)",
              (row["msg_id"], row["date"], row["kind"], row["parent_id"], row["title"], row["file_name"],
               row["duration"], path, time.time(), time.time()))
    c.commit()
    log(f"queued {m.id} [{row['kind']}{' of ' + str(row['parent_id']) if row['parent_id'] else ''}] "
        f"{row['duration']//60} min «{row['title']}»")


# ---------------------------------------------------------------- telegram (bot side, posting)
def bot_api(method, fields, files=()):
    """Bot API call; files = [(field, path)]. Multipart, stdlib only."""
    url = f"https://api.telegram.org/bot{env('TG_BOT_TOKEN')}/{method}"
    boundary = uuid.uuid4().hex
    body = bytearray()
    for k, v in fields.items():
        v = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n".encode() + v.encode() + b"\r\n"
    for k, p in files:
        p = Path(p)
        fname = p.name.replace('"', "")
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode() + p.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=bytes(body), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        res = json.loads(e.read() or b"{}")
    if not res.get("ok"):
        raise RuntimeError(f"Bot API {method}: {res}")
    return res["result"]


def post_files(md, pdf, caption, reply_to=None):
    fields = {"chat_id": env("TG_TARGET_CHANNEL"),
              "media": [{"type": "document", "media": "attach://md"},
                        {"type": "document", "media": "attach://pdf", "caption": caption}]}
    if reply_to:
        fields["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    for attempt in range(5):
        try:
            msgs = bot_api("sendMediaGroup", fields, [("md", md), ("pdf", pdf)])
            return msgs[0]["message_id"]
        except RuntimeError as e:
            m = re.search(r"'retry_after': (\d+)", str(e))
            if not m or attempt == 4:
                raise
            log(f"  Telegram rate limit, waiting {m.group(1)} s")
            time.sleep(int(m.group(1)) + 1)


# ---------------------------------------------------------------- building the files
def context(row, c):
    if row["kind"] == "cont":
        root = c.execute("select title from audio where msg_id=?", (row["parent_id"],)).fetchone()
        return CFG["prompt"]["continuation"].format(speaker=SPEAKER, title=root["title"])
    return CFG["prompt"]["lecture"].format(speaker=SPEAKER, title=row["title"])


def part_md(row, label):
    from timestamps import add_timestamps
    d = BASE / str(row["msg_id"])
    md = (d / MODEL_DIR / "transcript-emphasis.md").read_text(encoding="utf-8")
    seg = d / "local-asr" / "cohere" / "segments.jsonl"
    if row["asr"] == 1 and seg.exists():
        md, stats = add_timestamps(md, seg, label=label)
        log(f"  timestamps {row['msg_id']}: {stats}")
    return md


CONT_PREFIX = re.compile(r"^(?:تتمة|تكملة)(?:\s+(?:درس|الدرس|المجلس))?\s*[:：\-–—]?\s*")


def demote(md, title):
    """Continuation part: its '# …' becomes '## تتمة: …', other headings go one level down.
    The model often starts that heading with «تتمة» itself; drop it so it is not doubled."""
    out, first = [], True
    for line in md.split("\n"):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m and first and len(m.group(1)) == 1:
            rest = CONT_PREFIX.sub("", m.group(2).strip())
            out.append(f"## {title}: {rest}" if rest else f"## {title}")
            first = False
        elif m:
            out.append("#" * min(len(m.group(1)) + 1, 6) + " " + m.group(2))
        else:
            out.append(line)
    return "\n".join(out)


def slug(title):
    s = re.sub(r'[\\/:*?"<>|\n]+', " ", title)
    return re.sub(r"\s+", "_", s).strip("_")[:70]


def build(c, root, parts):
    """Merged md (+ YAML front matter) and pdf for root + continuation parts."""
    pub = BASE / str(root["msg_id"]) / "published"
    pub.mkdir(parents=True, exist_ok=True)
    body = part_md(root, "")
    for i, p in enumerate(parts, 1):
        label = "تتمة" if len(parts) == 1 else f"تتمة {i}"
        pm = part_md(p, label)
        # the section's first marker sits before its heading
        body += f"\n\n---\n\n{demote(pm, label)}"
    fm = {"title": root["title"], "speaker": SPEAKER, "source": "telegram", "channel": SOURCE,
          "date": root["date"][:10], "model": MODEL,
          "audio": [link(root["msg_id"])] + [link(p["msg_id"]) for p in parts],
          "duration_s": [root["duration"]] + [p["duration"] for p in parts], "reviewed": False}
    front = "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in fm.items()) + "---\n\n"
    md_path = pub / f"{root['msg_id']}-{slug(root['title'])}.md"
    md_path.write_text(front + body.strip() + "\n", encoding="utf-8")
    # Typst (cover page, contents, page numbers); headless Chrome if it fails.
    try:
        subprocess.run([str(HERE / "build-pdf-typst.sh"), str(md_path)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    except (subprocess.CalledProcessError, OSError) as e:
        err = (getattr(e, "stderr", None) or str(e)).strip()[-500:]
        log(f"typst PDF failed for {md_path.name}, falling back to Chrome: {err}")
        subprocess.run([str(HERE / "build-pdf.sh"), str(md_path), "-t", root["title"]], check=True,
                       stdout=subprocess.DEVNULL)
        md_path.with_suffix(".html").unlink(missing_ok=True)
    return md_path, md_path.with_suffix(".pdf")


def caption(root, parts):
    lines = [f"📝 {root['title']}", f"🎧 الصوت: {link(root['msg_id'])}"]
    for p in parts:
        lines.append(f"➕ التتمة: {link(p['msg_id'])}")
    lines.append(CFG["post"]["note" if SPEECH["enabled"] else "note_no_times"])
    return "\n".join(lines)[:1024]


# ---------------------------------------------------------------- workers
def ready(r):
    return r["gem"] == "done" and r["asr"] != 0


def asr_model():
    """A folder on disk if it is one, otherwise a Hugging Face id."""
    p = resolve(SPEECH["model"])
    return str(p) if p.is_dir() else SPEECH["model"]


async def asr_worker(c, wake):
    while True:
        r = c.execute("select * from audio where path!='' and asr=0 order by msg_id limit 1").fetchone()
        if r is None:
            wake.clear()
            try:
                await asyncio.wait_for(wake.wait(), 60)
            except asyncio.TimeoutError:
                pass
            continue
        if not SPEECH["enabled"]:
            upd(c, r["msg_id"], asr=2)
            continue
        out = BASE / str(r["msg_id"]) / "local-asr" / "cohere"
        out.mkdir(parents=True, exist_ok=True)
        log(f"ASR {r['msg_id']} ({r['duration']//60} min)")
        with open(out.parent / "cohere.log", "w") as lf:
            p = await asyncio.create_subprocess_exec(sys.executable, str(HERE / "local_asr_transcribe.py"), "cohere",
                                                     r["path"], str(out), "--model", asr_model(),
                                                     "--device", SPEECH["device"], "--batch", str(SPEECH["batch"]),
                                                     stdout=lf, stderr=subprocess.STDOUT)
            rc = await p.wait()
        ok = rc == 0 and (out / "segments.jsonl").exists()
        upd(c, r["msg_id"], asr=1 if ok else -1, error=None if ok else f"ASR exit {rc}, see {out.parent}/cohere.log")
        log(f"ASR {r['msg_id']} {'done' if ok else 'FAILED'}")


async def batch_worker(c):
    import batch_transcribe as bt
    while True:
        try:
            pend = c.execute("select * from audio where path!='' and gem='' order by msg_id").fetchall()
            newest = max((r["created"] for r in pend), default=0)
            if pend and time.time() - newest >= DEBOUNCE:
                items = [(str(r["msg_id"]), r["path"], context(r, c), BASE / str(r["msg_id"]) / "upload.json")
                         for r in pend]
                st = await asyncio.to_thread(bt.submit_requests, items,
                                             f"{SOURCE}-{pend[0]['msg_id']}-{pend[-1]['msg_id']}", JOBS, MODEL)
                for r in pend:
                    upd(c, r["msg_id"], gem="submitted", job=st["name"], gem_tries=r["gem_tries"] + 1)
                log(f"batch {st['name']} submitted: {[r['msg_id'] for r in pend]}")
            for (job,) in c.execute("select distinct job from audio where gem='submitted'").fetchall():
                res = await asyncio.to_thread(bt.fetch_responses, job, JOBS / (job.split("/")[-1] + ".responses.jsonl"))
                if res is None:
                    continue
                for r in c.execute("select * from audio where job=? and gem='submitted'", (job,)).fetchall():
                    e = res.get(str(r["msg_id"]))
                    d = BASE / str(r["msg_id"]) / MODEL_DIR
                    (d / "raw").mkdir(parents=True, exist_ok=True)
                    if e and e["text"] and e["finish"] == "STOP":
                        (d / "raw" / "batch.json").write_text(json.dumps(e["raw"], ensure_ascii=False, indent=2))
                        (d / "transcript-emphasis.md").write_text(e["text"], encoding="utf-8")
                        (d / "transcript.md").write_text(bt.strip_styling(e["text"]), encoding="utf-8")
                        upd(c, r["msg_id"], gem="done", cost=e["cost"], error=None)
                        log(f"gemini {r['msg_id']} done, ${e['cost']:.3f}")
                    else:
                        why = f"gemini finish={e and e['finish']}"
                        retry = r["gem_tries"] < 2
                        upd(c, r["msg_id"], gem="" if retry else "failed", error=why)
                        log(f"gemini {r['msg_id']} {why}; {'will retry' if retry else 'giving up'}")
        except (Exception, SystemExit) as e:  # transcribe.http() sys.exits on hard HTTP errors
            log(f"batch worker error: {e!r}")
        await asyncio.sleep(60 if c.execute("select 1 from audio where gem=''").fetchone() else POLL)


def single_call(row, ctx):
    """One direct call for one audio. Returns (markdown, cost). Raises if the answer is incomplete."""
    import transcribe as tr
    d = BASE / str(row["msg_id"]) / MODEL_DIR
    (d / "raw").mkdir(parents=True, exist_ok=True)
    text = tr.generate(MODEL, [{"role": "user", "parts": [{"audio": Path(row["path"])},
                                                          {"text": tr.single_prompt(ctx)}]}], d, "single.json")
    raw = json.loads((d / "raw" / "single.json").read_text(encoding="utf-8"))
    cost = 0.0
    for x in raw:
        if "usageMetadata" in x:
            u = x["usageMetadata"]
            cost += (u.get("promptTokenCount", 0) * CFG["cloud"]["price_in"] + (u.get("candidatesTokenCount", 0)
                     + u.get("thoughtsTokenCount", 0)) * CFG["cloud"]["price_out"]) / 1e6
        else:
            cost += (x.get("usage") or {}).get("cost") or 0
    last = raw[-1]
    finish = last.get("finish_reason") or (last.get("candidates") or [{}])[0].get("finishReason")
    if finish not in ("stop", "STOP"):
        raise RuntimeError(f"finish={finish}")
    return text, cost


async def single_worker(c):
    from batch_transcribe import strip_styling
    while True:
        r = c.execute("select * from audio where path!='' and gem='' order by msg_id limit 1").fetchone()
        if r is None:
            await asyncio.sleep(30)
            continue
        upd(c, r["msg_id"], gem_tries=r["gem_tries"] + 1)
        try:
            text, cost = await asyncio.to_thread(single_call, r, context(r, c))
            d = BASE / str(r["msg_id"]) / MODEL_DIR
            (d / "transcript-emphasis.md").write_text(text, encoding="utf-8")
            (d / "transcript.md").write_text(strip_styling(text), encoding="utf-8")
            upd(c, r["msg_id"], gem="done", cost=cost, error=None)
            log(f"cloud {r['msg_id']} done, ${cost:.3f}")
        except (Exception, SystemExit) as e:  # transcribe.http() sys.exits on hard HTTP errors
            retry = r["gem_tries"] + 1 < 2
            upd(c, r["msg_id"], gem="" if retry else "failed", error=str(e)[:500])
            log(f"cloud {r['msg_id']} {e!r}; {'will retry' if retry else 'giving up'}")
            await asyncio.sleep(30)


async def publish_worker(c):
    while True:
        try:
            for root in c.execute("select * from audio where kind='lecture' and post_id is null and gem!='failed' "
                                  "order by msg_id").fetchall():
                if not ready(root):
                    continue
                kids = c.execute("select * from audio where parent_id=? order by msg_id", (root["msg_id"],)).fetchall()
                waiting = [k for k in kids if not ready(k) and k["gem"] != "failed"
                           and time.time() - k["created"] < CHILD_WAIT]
                if waiting:
                    continue
                parts = [k for k in kids if ready(k)]
                md, pdf = await asyncio.to_thread(build, c, root, parts)
                pid = await asyncio.to_thread(post_files, md, pdf, caption(root, parts))
                for r in [root] + parts:
                    upd(c, r["msg_id"], post_id=pid)
                log(f"posted {root['msg_id']} (+{len(parts)} تتمة) as message {pid}")
                await ingest(md)
            for kid in c.execute("select * from audio where kind='cont' and post_id is null order by msg_id").fetchall():
                root = c.execute("select * from audio where msg_id=?", (kid["parent_id"],)).fetchone()
                if not ready(kid) or root is None or root["post_id"] is None:
                    continue
                parts = [k for k in c.execute("select * from audio where parent_id=? order by msg_id",
                                              (root["msg_id"],)).fetchall() if ready(k)]
                md, pdf = await asyncio.to_thread(build, c, root, parts)
                pid = await asyncio.to_thread(post_files, md, pdf, caption(root, parts), root["post_id"])
                for k in parts:
                    if k["post_id"] is None:
                        upd(c, k["msg_id"], post_id=pid)
                log(f"posted merged {root['msg_id']} (+{len(parts)} تتمة) as reply {pid}")
                await ingest(md)
        except (Exception, SystemExit) as e:
            log(f"publish worker error: {e!r}")
        await asyncio.sleep(30)


async def ingest(md):
    p = await asyncio.create_subprocess_exec(sys.executable, str(HERE / "ingest.py"), str(md),
                                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    _, err = await p.communicate()
    if p.returncode:
        log(f"ingest failed for {md}: {err.decode()[-500:]}")


# ---------------------------------------------------------------- commands
async def cmd_login(a):
    from telethon.tl.functions.channels import JoinChannelRequest
    client = user_client()
    me = await start_user(client)
    SESSION.with_suffix(".session").chmod(0o600)
    print(f"logged in as {me.first_name} (id {me.id})")
    src = await client.get_entity(SOURCE)
    if getattr(src, "left", False):
        if input(f"you are not a member of @{SOURCE}; join it now (needed for live updates)? [y/N] ").lower() == "y":
            await client(JoinChannelRequest(src))
            print("joined")
    print("\nyour channels (put the target's id in .env as TG_TARGET_CHANNEL):")
    async for d in client.iter_dialogs():
        if d.is_channel and not d.is_group and getattr(d.entity, "creator", False):
            print(f"  {d.id}\t{d.name}")
    await client.disconnect()


async def cmd_backfill(a):
    c = db(":memory:" if a.dry_run else None)  # dry run: nothing written, nothing downloaded
    client = user_client()
    await start_user(client)
    since = datetime.now(timezone.utc) - timedelta(days=a.days)
    msgs = [m async for m in client.iter_messages(SOURCE, offset_date=since, reverse=True)]
    total, rows = 0, []
    for m in msgs:
        row = await classify(client, c, m, download=not a.dry_run)
        if row is None:
            if m.fwd_from and is_audio(m):
                print(f"  skip forwarded audio {m.id}")
            continue
        rows.append((m, row))
        if a.dry_run:
            await queue(client, c, m, row, download=False)  # so later continuations find it
        total += row["duration"]
        print(f"  {m.id}  {m.date:%m-%d %H:%M}  {row['duration']//60:3d} min  "
              f"{row['kind']:7} {row['parent_id'] or '':6}  «{row['title']}»  [{row['file_name']}]")
    print(f"{len(rows)} audios, {total/3600:.1f} h, est. ${total/3600*CFG["cloud"]["estimate_per_hour"]:.2f}")
    if not a.dry_run:
        for m, row in rows:
            await queue(client, c, m, row)
        if msgs:
            kv_set(c, "last_seen_id", max(int(kv_get(c, "last_seen_id", 0)), msgs[-1].id))
        print("queued; now start `run` (or the service) to process them")
    await client.disconnect()


async def cmd_run(a):
    from telethon import events
    if not env("TG_TARGET_CHANNEL"):
        sys.exit("TG_TARGET_CHANNEL missing")
    c = db()
    client = user_client()
    await start_user(client)
    wake = asyncio.Event()
    lock = asyncio.Lock()

    async def handle(m):
        async with lock:
            row = await classify(client, c, m)
            if row:
                await queue(client, c, m, row)
                wake.set()
            if m.id > int(kv_get(c, "last_seen_id", 0)):
                kv_set(c, "last_seen_id", m.id)

    last = kv_get(c, "last_seen_id")
    if last is None:
        newest = (await client.get_messages(SOURCE, limit=1))[0]
        kv_set(c, "last_seen_id", newest.id)
        log(f"first run: watching from message {newest.id}")
    else:
        n = 0
        async for m in client.iter_messages(SOURCE, min_id=int(last), reverse=True):
            await handle(m)
            n += 1
        log(f"caught up {n} messages after {last}")

    @client.on(events.NewMessage(chats=SOURCE))
    async def on_new(ev):
        try:
            await handle(ev.message)
        except Exception as e:
            log(f"handler error on {ev.message.id}: {e!r}")

    log(f"listening to @{SOURCE}")
    await asyncio.gather(client.run_until_disconnected(), asr_worker(c, wake),
                         batch_worker(c) if METHOD == "gemini-batch" else single_worker(c), publish_worker(c))


def cmd_status(a):
    c = db()
    print(f"last_seen_id={kv_get(c, 'last_seen_id')}")
    for r in c.execute("select * from audio order by msg_id"):
        print(f"{r['msg_id']} {r['kind']:7} {r['parent_id'] or '':6} asr={r['asr']:2} gem={r['gem'] or '-':9} "
              f"post={r['post_id'] or '-':5} ${r['cost'] or 0:.3f} {r['duration']//60:3d}m «{r['title'][:50]}» "
              f"{r['error'] or ''}")


def cmd_retry(a):
    c = db()
    upd(c, a.msg_id, gem="", gem_tries=0, asr=0, post_id=None, error=None)
    print(f"reset {a.msg_id}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("login")
    x = sp.add_parser("backfill")
    x.add_argument("--days", type=float, default=10)
    x.add_argument("--dry-run", action="store_true")
    sp.add_parser("run")
    sp.add_parser("status")
    x = sp.add_parser("retry")
    x.add_argument("msg_id", type=int)
    a = ap.parse_args()
    if a.cmd in ("status", "retry"):
        return {"status": cmd_status, "retry": cmd_retry}[a.cmd](a)
    asyncio.run({"login": cmd_login, "backfill": cmd_backfill, "run": cmd_run}[a.cmd](a))


if __name__ == "__main__":
    main()
