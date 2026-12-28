# Follow another channel

Ask the channel's owner where appropriate, and tell your readers the text is automatic.

## Usually enough: edit `config.toml`

| Setting | Change it to |
|---|---|
| `source.channel` | the public channel name, without @ |
| `source.speaker` | the speaker's name |
| `titles.marker` | a symbol that marks a post as a title (it is removed from the title), or `""` |
| `titles.continuation_words` | words that mean "continues the previous audio", or `[]` |
| `prompt.lecture` | a sentence that tells the model what the audio is |
| `post.note` | the note under each post |
| `paths.data`, `paths.session`, `paths.index` | new folders, if you follow two channels on one computer |

Following two channels means two copies of the project, each with its own `.env`. Give each its own login and target channel.

## Sometimes needed: edit the code

This channel posts a title as text, then the audio. If yours is different, change these in `scripts/watch.py`:

| Difference | Function |
|---|---|
| The title is in the caption or file name | `find_title`, `classify` |
| Continuations are marked another way | `classify` |
| Forwarded audios should count | `classify`, `find_title`, `previous_audio` |
| Videos should count | `is_audio` (ffmpeg already extracts the sound) |
| The post should look different | `caption`, `post_files` |

Not Arabic? Also change the prompts in `scripts/transcribe.py`, the right-to-left layout and Arabic labels in `scripts/typst/template.typ` and `scripts/build-pdf.sh`, and the language `ar` in `scripts/local_asr_transcribe.py`. Cohere's model here is for Arabic and English.

## Or ask your AI agent

Fill in the brackets and paste:

> Read AGENTS.md and docs/OTHER_CHANNELS.md. I want this project to follow the Telegram channel [NAME]. The speaker is [SPEAKER]. Here is how the channel posts: [title before the audio / title in the caption / …]. Here is how it marks continuations: [HOW, or "it has none"]. Make config.toml for it. Change the code only if the settings cannot do it, and add tests for what you change. Run the tests. Then give me the `backfill --dry-run` command to check. Do not run `login`, `backfill` without `--dry-run`, or `run`.
