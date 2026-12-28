import asyncio, importlib, json, os, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
MODS = ["config", "transcribe", "batch_transcribe", "textalign", "timestamps", "ingest", "watch"]


def load(tmp, extra=""):
    """Import watch with a temporary settings file."""
    p = Path(tmp) / "t.toml"
    paths = f'[paths]\ndata="{tmp}/data"\nsession="{tmp}/session"\nindex="{tmp}/i.db"\n'
    p.write_text(paths + extra, encoding="utf-8")
    for m in MODS:
        sys.modules.pop(m, None)
    with mock.patch.dict(os.environ, {"TADWEEN_CONFIG": str(p)}):
        return importlib.import_module("watch")


def msg(i, text="", audio=False, name=None, fwd=None, reply=None, media=None):
    f = NS(name=name, title=None, performer=None, mime_type="audio/mp4", duration=60, size=1) if audio else None
    return NS(id=i, message=text, file=f, audio=audio, voice=None, action=None, fwd_from=fwd,
              media=media or (1 if audio else None), date=datetime(2026, 12, 1, tzinfo=timezone.utc),
              reply_to=NS(reply_to_msg_id=reply) if reply else None)


class Client:
    def __init__(self, *ms):
        self.ms = {m.id: m for m in ms}

    async def get_messages(self, _, ids):
        return self.ms.get(ids)

    async def iter_messages(self, _, max_id, limit):
        for i in sorted((i for i in self.ms if i < max_id), reverse=True)[:limit]:
            yield self.ms[i]


class Base(unittest.TestCase):
    extra = ""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.w = load(self.t.name, self.extra)
        self.c = self.w.db()
        self.addCleanup(self.c.close)

    def classify(self, client, m):
        return asyncio.run(self.w.classify(client, self.c, m, download=False))

    def add(self, i, kind="lecture", parent=None, path="/x.mp3", title="درس"):
        self.c.execute("insert into audio(msg_id,date,kind,parent_id,title,file_name,duration,path,created) "
                       "values(?,?,?,?,?,?,?,?,0)", (i, "2026-12-01T00:00:00", kind, parent, title, "", 60, path))
        self.c.commit()


class Rules(Base):
    def test_unrelated_post_is_not_the_title(self):
        name = "\u200e\u2068الصحيح_المسند_من_آثار_العشرة_26\u2069.m4a"
        stray = msg(2, "سلام عليكم ورحمة الله انشر فاتورتي من فضلك")
        m = msg(3, audio=True, name=name)
        title = lambda *ms: self.classify(Client(*ms, m), m)["title"]
        self.assertEqual(title(stray), "الصحيح المسند من آثار العشرة 26")
        self.assertEqual(title(msg(1, "الصحيح المسند (26)"), stray), "الصحيح المسند (26)")
        self.assertEqual(title(msg(1, "مجلس جديد 👇"), stray), "مجلس جديد")

    def test_generic_file_name_keeps_nearest_post(self):
        for name in ("AUD-2026.m4a", None):
            m = msg(2, audio=True, name=name)
            self.assertEqual(self.classify(Client(msg(1, "درس الفقه"), m), m)["title"], "درس الفقه")

    def test_title_marker_removed(self):
        m = msg(2, audio=True, name="a.m4a")
        self.assertEqual(self.classify(Client(msg(1, "درس  الفقه 👇"), m), m)["title"], "درس الفقه")

    def test_title_stops_at_previous_audio(self):
        m = msg(3, audio=True, name="my_file.m4a")
        self.assertEqual(self.classify(Client(msg(1, "قديم"), msg(2, audio=True, name="x.m4a"), m), m)["title"], "my file")

    def test_forward_and_text_ignored(self):
        m = msg(2, audio=True, name="a.m4a", fwd=1)
        self.assertIsNone(self.classify(Client(m), m))
        self.assertIsNone(self.classify(Client(), msg(3, "نص")))

    def test_continuation_by_word(self):
        self.add(1)
        m = msg(2, audio=True, name="تتمة مهمة.m4a")
        r = self.classify(Client(msg(1, audio=True, name="a.m4a"), m), m)
        self.assertEqual((r["kind"], r["parent_id"]), ("cont", 1))

    def test_continuation_by_reply(self):
        self.add(1)
        m = msg(9, audio=True, name="b.m4a", reply=1)
        r = self.classify(Client(msg(1, audio=True, name="a.m4a"), m), m)
        self.assertEqual((r["kind"], r["parent_id"]), ("cont", 1))

    def test_caption(self):
        self.add(1)
        r = self.c.execute("select * from audio").fetchone()
        cap = self.w.caption(r, [])
        self.assertIn("https://t.me/doros_alkulify/1", cap)
        self.assertIn("⏱", cap)

    def test_merge_headings(self):
        self.assertEqual(self.w.demote("# أ\n## ب", "تتمة"), "## تتمة: أ\n### ب")

    def test_continuation_word_not_doubled(self):
        for heading, label, want in [("تتمة: أ", "تتمة 1", "## تتمة 1: أ"),
                                     ("تتمة درس: أ", "تتمة", "## تتمة: أ"),
                                     ("تكملة أ", "تتمة", "## تتمة: أ"),
                                     ("تتمة", "تتمة", "## تتمة"),
                                     ("تتمات المسائل", "تتمة", "## تتمة: تتمات المسائل")]:
            self.assertEqual(self.w.demote(f"# {heading}", label), want)


class SpeechOff(Base):
    extra = "[speech]\nenabled=false\n"

    def test_skipped_not_failed(self):
        self.add(1)

        async def go():
            t = asyncio.create_task(self.w.asr_worker(self.c, asyncio.Event()))
            await asyncio.sleep(0.2)
            t.cancel()
        asyncio.run(go())
        r = self.c.execute("select * from audio").fetchone()
        self.assertEqual((r["asr"], r["error"]), (2, None))
        self.c.execute("update audio set gem='done'")
        self.assertTrue(self.w.ready(self.c.execute("select * from audio").fetchone()))
        self.assertNotIn("⏱", self.w.caption(r, []))


class Single(Base):
    extra = '[cloud]\nmethod="single"\nmodel="qwen/q"\n'

    def call(self, raw):
        import transcribe
        self.add(1)
        r = self.c.execute("select * from audio").fetchone()

        def fake(model, convo, out, name, effort=None):
            (out / "raw" / name).write_text(json.dumps(raw))
            return "# نص\n"
        with mock.patch.object(transcribe, "generate", fake):
            return self.w.single_call(r, "ctx")

    def test_openrouter(self):
        self.assertEqual(self.call([{"finish_reason": "stop", "usage": {"cost": 0.02}}]), ("# نص\n", 0.02))
        self.assertTrue((self.w.BASE / "1" / "qwen__q").is_dir())

    def test_gemini_cost(self):
        raw = [{"candidates": [{"finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 1_000_000, "candidatesTokenCount": 500_000, "thoughtsTokenCount": 500_000}}]
        self.assertAlmostEqual(self.call(raw)[1], 0.75 + 3.75)

    def test_cut_answer_rejected(self):
        with self.assertRaises(RuntimeError):
            self.call([{"finish_reason": "length", "usage": {}}])

    def test_worker_stops_after_two_failures(self):
        self.add(1)

        async def go():
            real = asyncio.sleep
            with mock.patch.object(self.w, "single_call", side_effect=SystemExit("HTTP 400")) as m, \
                 mock.patch.object(self.w.asyncio, "sleep", lambda s: real(0.01)):
                t = asyncio.create_task(self.w.single_worker(self.c))
                await real(0.3)
                t.cancel()
                return m.call_count
        self.assertEqual(asyncio.run(go()), 2)
        self.assertEqual(self.c.execute("select gem from audio").fetchone()[0], "failed")


class Batch(Base):
    def test_fetch_and_cost(self):
        import batch_transcribe as bt
        line = json.dumps({"key": "1", "response": {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "فكر", "thought": True}, {"text": "# نص"}]}}],
            "usageMetadata": {"promptTokenCount": 1_000_000, "candidatesTokenCount": 0}}})
        st = {"metadata": {"state": "BATCH_STATE_SUCCEEDED"}, "response": {"responsesFile": "files/x"}}
        with mock.patch.object(bt, "get_batch", return_value=st), mock.patch.object(bt, "env", return_value="k"), \
             mock.patch.object(bt, "http", return_value=({}, line.encode())):
            r = bt.fetch_responses("batches/1")["1"]
        self.assertEqual((r["text"], r["finish"], r["cost"]), ("# نص\n", "STOP", 0.75))

    def test_not_finished(self):
        import batch_transcribe as bt
        with mock.patch.object(bt, "get_batch", return_value={"metadata": {"state": "BATCH_STATE_RUNNING"}}):
            self.assertIsNone(bt.fetch_responses("batches/1"))


class OtherChannel(Base):
    extra = '[source]\nchannel="other"\nspeaker="فلان"\n[titles]\nmarker=""\ncontinuation_words=[]\n'

    def test_settings_used(self):
        self.add(1)
        r = self.c.execute("select * from audio").fetchone()
        self.assertIn("فلان", self.w.context(r, self.c))
        self.assertIn("t.me/other/1", self.w.caption(r, []))
        self.assertIsNone(self.w.CONT_RE.search("تتمة"))
        self.assertEqual(self.w.clean_title("عنوان 👇"), "عنوان 👇")

    def test_unknown_setting_refused(self):
        with self.assertRaises(SystemExit):
            load(self.t.name, "[source]\nchanel='x'\n")


class Times(Base):
    def test_markers_and_index(self):
        import ingest, timestamps
        seg = Path(self.t.name) / "s.jsonl"
        seg.write_text("\n".join(json.dumps({"start": a, "end": b, "text": t}) for a, b, t in
                                 [(0, 20, "بسم الله الرحمن الرحيم"), (20, 40, "قال المصنف رحمه الله")]))
        md, st = timestamps.add_timestamps("# ع\n\nبسم الله الرحمن الرحيم\n\nقال المصنف رحمه الله\n", seg)
        self.assertIn("<!-- ⏱ 00:00:20 -->\nقال", md)
        self.assertEqual(st["match_rate"], 1.0)
        again = timestamps.add_timestamps(md, seg)[0]  # only blank lines may differ
        self.assertEqual(again.split(), md.split())
        self.assertEqual([p[1] for p in ingest.passages(md)], [0, 20])


if __name__ == "__main__":
    unittest.main()
