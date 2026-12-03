# For AI agents

Read README.md first, then the page in `docs/` that fits the task. The guides are in Arabic; keep them in Arabic.

## Never do without the operator's clear approval

- Run `watch.py run`, `backfill` without `--dry-run`, or `retry`. They cost money and post publicly.
- Start a second copy while one is running. It posts everything twice.
- Print, commit or send `.env` or any `*.session` file. A session file controls a person's Telegram account.

`login` needs the operator: it asks for their phone code.

## Files

| File | Job |
|---|---|
| `scripts/watch.py` | the service: reads Telegram, queues, builds, posts |
| `scripts/config.py` | loads `config.example.toml` (the defaults), then `config.toml` |
| `scripts/batch_transcribe.py` | Gemini batch jobs |
| `scripts/transcribe.py` | prompts, direct calls to Gemini and OpenRouter |
| `scripts/local_asr_transcribe.py` | local speech model |
| `scripts/timestamps.py` | matches both texts and adds hidden ⏱ marks |
| `scripts/ingest.py` | search index, rebuilt from the text files |
| `benchmark/` | why these models were chosen. Not needed to run |

## Rules

- New settings go in `config.example.toml`. Secrets go in `.env`.
- The ⏱ mark format is shared by `timestamps.py` and `ingest.py`. Change both together.
- In the queue, `asr` is 0 waiting, 1 done, 2 skipped, -1 failed. A lesson is posted in all cases but 0.
- `transcribe.http()` ends with `sys.exit` on errors, so workers catch `SystemExit`.
- Before finishing: `python -m unittest discover -s tests`.
