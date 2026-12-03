#!/usr/bin/env python3
"""(Re)index transcript Markdown files into data/tadween.db, the searchable store behind a future MCP server.

The md files are the source of truth (reviewers edit them); this DB is derived and can be rebuilt any time.
Each block between hidden ⏱ markers becomes a passage with its audio time, so a search hit can be cited
like Shamela cites a page: «<lecture title> ⏱ 00:12:34» + link to the audio.

Usage:
  scripts/ingest.py FILE.md [FILE.md ...]          front matter supplies title/speaker/audio links
  scripts/ingest.py FILE.md --title T --audio URL --speaker S --series S   (for md without front matter)
  scripts/ingest.py --search "كلمة"                quick FTS check

Front matter (written by watch.py): one `key: <json value>` per line between --- lines:
  title, speaker, series, source, channel, date, model, audio (list of urls, one per part), duration_s, reviewed
"""
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import CFG, ROOT, resolve  # noqa: E402
from textalign import key  # noqa: E402

DB = resolve(CFG["paths"]["index"])
MARK = re.compile(r"<!--\s*⏱\s*(?:(تتمة)(?:\s+(\d+))?\s+)?(\d\d):(\d\d):(\d\d)\s*-->")
HEADING = re.compile(r"^\s*(#{1,6})\s+(.*)$")

SCHEMA = """
create table if not exists speaker(id integer primary key, name text unique);
create table if not exists series(id integer primary key, title text, speaker_id integer, unique(title, speaker_id));
create table if not exists lecture(
  id integer primary key, series_id integer, speaker_id integer, title text, source text,
  source_url text unique, date text, duration_s integer, md_path text, model text, reviewed integer);
create table if not exists part(lecture_id integer, n integer, audio_url text, duration_s integer,
  primary key(lecture_id, n));
create table if not exists passage(
  id integer primary key, lecture_id integer, part integer, ord integer, heading_path text,
  kind text, text text, t_start integer, t_end integer);
create index if not exists passage_lecture on passage(lecture_id, part, ord);
create virtual table if not exists passage_fts using fts5(norm, tokenize='unicode61 remove_diacritics 2');
"""


def norm(text):
    """Same normalisation as the alignment (no diacritics, unified alef/ya/ta marbuta, hamza seats)."""
    return " ".join(k for k in (key(t) for t in text.split()) if k)


def plain(text):
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text, flags=re.S)
    text = re.sub(r"(?<![*\w])\*(?!\s)([^*\n]+?)\*(?!\*)", r"\1", text)
    return re.sub(r"^\s*(>\s?|[-*+]\s|\d+[.)]\s)", "", text, flags=re.M).strip()


def front_matter(md):
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    if not m:
        return {}, md
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        v = v.strip()
        try:
            meta[k.strip()] = json.loads(v)
        except json.JSONDecodeError:
            meta[k.strip()] = v
    return meta, md[m.end():]


def kind_of(block):
    if "﴿" in block:
        return "verse"
    if re.match(r"^\s*>", block):
        return "quote"
    if re.match(r"^\s*([-*+]|\d+[.)])\s", block):
        return "list"
    return "para"


def passages(body):
    """[(part, t_start_s, heading_path, kind, text)] — one per ⏱ block; headings update the path."""
    out, heads = [], {}
    part, t = 1, 0
    pos = 0
    chunks = []
    for m in MARK.finditer(body):
        chunks.append((body[pos:m.start()], part, t))
        part = 1 if not m.group(1) else 1 + int(m.group(2) or 1)
        t = int(m.group(3)) * 3600 + int(m.group(4)) * 60 + int(m.group(5))
        pos = m.end()
    chunks.append((body[pos:], part, t))
    for text, p, ts in chunks:
        buf = []
        for line in text.strip().split("\n"):
            h = HEADING.match(line)
            if h:
                lvl = len(h.group(1))
                heads = {k: v for k, v in heads.items() if k < lvl}
                heads[lvl] = plain(h.group(2))
            elif line.strip() and line.strip() != "---":
                buf.append(line)
        if buf:
            block = "\n".join(buf)
            out.append((p, ts, " › ".join(heads[k] for k in sorted(heads)), kind_of(block), plain(block)))
    return out


def get_id(c, table, col, val, **extra):
    if not val:
        return None
    r = c.execute(f"select id from {table} where {col}=?" + "".join(f" and {k}=?" for k in extra),
                  (val, *extra.values())).fetchone()
    if r:
        return r[0]
    cols = [col, *extra]
    return c.execute(f"insert into {table}({','.join(cols)}) values({','.join('?' * len(cols))})",
                     (val, *extra.values())).lastrowid


def ingest(c, path, over):
    md = Path(path).read_text(encoding="utf-8")
    meta, body = front_matter(md)
    meta.update({k: v for k, v in over.items() if v})
    audio = meta.get("audio") or []
    audio = [audio] if isinstance(audio, str) else audio
    durs = meta.get("duration_s") or []
    durs = [durs] if isinstance(durs, int) else durs
    if not audio:
        sys.exit(f"{path}: no audio url (front matter `audio` or --audio)")
    if not meta.get("title"):
        h = re.search(r"^#\s+(.*)$", body, re.M)
        meta["title"] = plain(h.group(1)) if h else Path(path).stem
    spk = get_id(c, "speaker", "name", meta.get("speaker"))
    ser = get_id(c, "series", "title", meta.get("series"), speaker_id=spk) if meta.get("series") else None
    row = c.execute("select id from lecture where source_url=?", (audio[0],)).fetchone()
    vals = (ser, spk, meta["title"], meta.get("source"), audio[0], meta.get("date"),
            sum(d or 0 for d in durs) or None, str(Path(path).resolve().relative_to(ROOT))
            if Path(path).resolve().is_relative_to(ROOT) else str(path), meta.get("model"),
            int(bool(meta.get("reviewed"))))
    if row:
        lid = row[0]
        c.execute("update lecture set series_id=?,speaker_id=?,title=?,source=?,source_url=?,date=?,duration_s=?,"
                  "md_path=?,model=?,reviewed=? where id=?", (*vals, lid))
        old = [r[0] for r in c.execute("select id from passage where lecture_id=?", (lid,))]
        c.executemany("delete from passage_fts where rowid=?", [(i,) for i in old])
        c.execute("delete from passage where lecture_id=?", (lid,))
        c.execute("delete from part where lecture_id=?", (lid,))
    else:
        lid = c.execute("insert into lecture(series_id,speaker_id,title,source,source_url,date,duration_s,md_path,"
                        "model,reviewed) values(?,?,?,?,?,?,?,?,?,?)", vals).lastrowid
    for n, url in enumerate(audio, 1):
        c.execute("insert into part values(?,?,?,?)", (lid, n, url, durs[n - 1] if n - 1 < len(durs) else None))
    ps = passages(body)
    for i, (p, ts, hp, kind, text) in enumerate(ps):
        nxt = ps[i + 1][1] if i + 1 < len(ps) and ps[i + 1][0] == p else (durs[p - 1] if p - 1 < len(durs) else None)
        pid = c.execute("insert into passage(lecture_id,part,ord,heading_path,kind,text,t_start,t_end) "
                        "values(?,?,?,?,?,?,?,?)", (lid, p, i, hp, kind, text, ts, nxt)).lastrowid
        c.execute("insert into passage_fts(rowid, norm) values(?,?)", (pid, norm(text)))
    c.commit()
    print(f"{path}: lecture {lid}, {len(audio)} part(s), {len(ps)} passages")


def search(c, q):
    for r in c.execute("""select l.title, p.part, p.t_start, pa.audio_url, substr(p.text, 1, 160)
                          from passage_fts f join passage p on p.id=f.rowid join lecture l on l.id=p.lecture_id
                          join part pa on pa.lecture_id=l.id and pa.n=p.part
                          where passage_fts match ? order by rank limit 10""", (norm(q),)):
        t = r[2] or 0
        print(f"«{r[0]}» {'تتمة ' if r[1] > 1 else ''}⏱ {t//3600:02d}:{t%3600//60:02d}:{t%60:02d}  {r[3]}\n    {r[4]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--title"); ap.add_argument("--audio"); ap.add_argument("--speaker"); ap.add_argument("--series")
    ap.add_argument("--source"); ap.add_argument("--db", default=str(DB))
    ap.add_argument("--search")
    a = ap.parse_args()
    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(a.db)
    c.executescript(SCHEMA)
    over = {"title": a.title, "audio": a.audio, "speaker": a.speaker, "series": a.series, "source": a.source}
    for f in a.files:
        ingest(c, f, over)
    if a.search:
        search(c, a.search)


if __name__ == "__main__":
    main()
