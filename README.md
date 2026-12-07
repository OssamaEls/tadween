# tadween

[العربية](README.ar.md)

tadween watches a Telegram channel of Arabic lessons. When a new audio appears, it writes a transcript and posts it to your own channel as a PDF and an editable text file.

It was built for [@doros_alkulify](https://t.me/doros_alkulify) and posts to [@tafrighDurusAlKhulify](https://t.me/tafrighDurusAlKhulify). It is a personal, unofficial project. You can point it at another channel.

> **The transcripts are automatic and contain mistakes.** When in doubt, the audio is the reference.

## What you get

- A full transcript of every new audio lesson, with headings and paragraphs. Qur'an verses are in ﴿ ﴾, and the text of the book being explained is set apart.
- Styling that highlights key points, rulings and book titles.
- Two files per lesson: a PDF to read (with a cover page, page numbers and a table of contents), and an md file to review and correct.
- A link to the original audio in each post.
- Hidden time marks in the md file (such as ⏱ 00:12:34) before each paragraph, so a reviewer can find the place in the audio. They do not show in the PDF.
- A continuation («تتمة») is merged into its lesson's files. If the lesson was already posted, the new files are posted as a reply to it.
- A local search index of the transcripts.

## When it works

- When a new audio file is posted. The transcript usually follows in 15 to 30 minutes, sometimes later.
- The title comes from the text post before the audio, or else from the file's title or name.
- An audio is a continuation if it replies to an earlier audio, or if its file name, title or caption contains «تتمة» or «تكملة».
- If the computer stops, it catches up when it is back.

## When it does not

- Posts forwarded from other channels.
- Videos, YouTube links, live streams, PDFs and text posts.
- Lessons posted before the service started, unless you queue them with `backfill`.

## How it works

```
new audio ─┬─ Gemini (paid, cloud) ──── writes and formats the text ─┐
           └─ Cohere (free, local) ──── supplies the times ──────────┴─ text file + PDF ─ Telegram bot posts them
```

- **PDF:** made by [Typst](https://typst.app) from a template contributed by a brother who follows the channel. No browser needed.
- **Cost:** about $0.25 per hour of audio.
- **GPU:** not required. Cohere also runs on a fast CPU, or you can turn it off and lose only the time marks.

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

## Suggestions and mistakes

Send a direct message to the [transcript channel](https://t.me/tafrighDurusAlKhulify).

## Licence

The code is under the [MIT licence](LICENSE). The lessons and the benchmark transcripts of them belong to their speaker and are not covered by it.
