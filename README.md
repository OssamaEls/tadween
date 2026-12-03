# tadween

[العربية](README.ar.md)

tadween watches a Telegram channel of Arabic lessons. When a new audio appears, it writes a transcript and posts it to your own channel as a PDF and an editable text file.

It was built for [@doros_alkulify](https://t.me/doros_alkulify) and posts to [@tafrighDurusAlKhulify](https://t.me/tafrighDurusAlKhulify). It is a personal, unofficial project. You can point it at another channel.

> **The transcripts are automatic and contain mistakes.** When in doubt, the audio is the reference.

## How it works

```
new audio ─┬─ Gemini (paid, cloud) ──── writes and formats the text ─┐
           └─ Cohere (free, local) ──── supplies the times ──────────┴─ text file + PDF ─ Telegram bot posts them
```

- **Cost:** about $0.25 per hour of audio.
- **GPU:** not required. Cohere also runs on a fast CPU, or you can turn it off and lose only the time marks.
- **Delay:** usually 15 to 30 minutes after the audio is posted.

## Where to go

| I want to… | Read |
|---|---|
| install it | [Setup](docs/SETUP.md) |
| restart this service if it stopped | [Handover](docs/HANDOVER.md) |
| follow another channel | [Other channels](docs/OTHER_CHANNELS.md) |
| know the cost and the computer needed | [Costs and hardware](docs/COSTS_AND_HARDWARE.md) |
| know why we pay for Gemini Hydrogen | [Benchmark](benchmark/README.md) |
| change the PDF's look | [PDF](docs/BUILD.md) |
| let an AI agent work on it | [AGENTS.md](AGENTS.md) |

## Licence

The code is under the [MIT licence](LICENSE). The lessons and the benchmark transcripts of them belong to their speaker and are not covered by it.
