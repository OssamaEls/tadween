# Handover: restart the service if it stops

**First check that the original is really stopped.** Two running copies post every lesson twice.

1. Follow [Setup](SETUP.md). Keep the settings as they are: they already point to @doros_alkulify.
2. Choose where to post:
   - **Your own channel:** nothing more to ask.
   - **The existing channel:** its owner must add your bot as an admin.
3. Find the last lesson posted, then queue what came after it:

   ```bash
   .venv/bin/python scripts/watch.py backfill --days 7 --dry-run
   .venv/bin/python scripts/watch.py backfill --days 7
   ```

   Choose the number of days with care: every queued lesson is paid for and posted, even if the old service already posted it.
4. Start the service (Setup, step 7).

## What is not in this repository

Each operator makes their own:

- keys and the bot token (`.env`)
- the Telegram login file (`data/telegram/user.session`). Whoever holds it controls that Telegram account. **Never share it.**
- the queue and search index. They start empty. Transcripts already posted stay on Telegram.

## If Gemini Hydrogen is no longer available

Set another Gemini model name in `config.toml`, or use Qwen:

```toml
[cloud]
method = "single"
model = "qwen/qwen3.8-omni-flash"
```

Also change the word Gemini in `[post]`. Qwen makes more mistakes: see the [benchmark](../benchmark/README.md). It accepts audios of up to about 55 minutes.
