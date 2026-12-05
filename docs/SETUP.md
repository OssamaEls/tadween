# Setup

Tested on Linux (Ubuntu) with Python 3.12. Python 3.11 is the minimum.

## 1. Install programs

```bash
sudo apt install ffmpeg pandoc python3-venv     # pandoc 2.19 or newer
```

The PDF is made by Typst, which needs Pandoc 3.2 or newer and the Amiri font. No root is needed:

```bash
# Typst: one program
curl -L https://github.com/typst/typst/releases/latest/download/typst-x86_64-unknown-linux-musl.tar.xz | tar xJ
install -D typst-x86_64-unknown-linux-musl/typst ~/.local/bin/typst

# Pandoc 3.2+, if apt's is older (pandoc --version). Kept apart from the system one.
v=3.14; curl -L https://github.com/jgm/pandoc/releases/download/$v/pandoc-$v-linux-amd64.tar.gz | tar xz
mkdir -p ~/.local/opt && mv pandoc-$v ~/.local/opt/pandoc

# Amiri
curl -LO https://github.com/aliftype/amiri/releases/download/1.003/Amiri-1.003.zip && unzip Amiri-1.003.zip
mkdir -p ~/.local/share/fonts/amiri && cp Amiri-1.003/*.ttf ~/.local/share/fonts/amiri/ && fc-cache -f
```

Also install Google Chrome, Chromium or Edge if you can: it makes the PDF when Typst fails.

## 2. Install the code

```bash
git clone https://github.com/OssamaEls/tadween && cd tadween
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env
cp config.example.toml config.toml
```

## 3. Fill in `.env`

| Key | Where to get it |
|---|---|
| `GEMINI_API_KEY` | aistudio.google.com. It must be a **paid** key: the free one refused batch jobs |
| `TG_API_ID`, `TG_API_HASH` | my.telegram.org |
| `TG_BOT_TOKEN` | @BotFather. Then add the bot to your channel as an admin |
| `TG_TARGET_CHANNEL` | printed by `login` below |

## 4. Choose how to get the time marks

**Without them:** set `enabled = false` under `[speech]` in `config.toml`. Skip to step 5.

**With them:**

1. Install PyTorch for your computer from [pytorch.org](https://pytorch.org/get-started/locally/) into `.venv`.
2. `.venv/bin/pip install -r requirements-asr.txt`
3. Accept the terms of [the Cohere model](https://huggingface.co/CohereLabs/cohere-transcribe-arabic-07-2026) on Hugging Face, then run `.venv/bin/hf auth login`. The 4.1 GB model downloads on first use.
4. No GPU? Set `device = "cpu"`.

## 5. Log in

```bash
.venv/bin/python scripts/watch.py login
```

Enter **your phone number, not the bot token**. A bot cannot read other people's channels. Your account only reads. The bot does the posting.

## 6. Try, then run

```bash
.venv/bin/python scripts/watch.py backfill --days 3 --dry-run   # only lists audios and the estimated cost
.venv/bin/python scripts/watch.py backfill --days 3             # queues them
.venv/bin/python scripts/watch.py run                           # transcribes (paid) and posts
```

## 7. Keep it running

```bash
mkdir -p ~/.config/systemd/user
cp deploy/tadween.service ~/.config/systemd/user/     # check both paths inside
systemctl --user daemon-reload
systemctl --user enable --now tadween
loginctl enable-linger "$USER"                        # keeps running after you log out
journalctl --user -u tadween -f                       # watch the log
```

## Problems

- `watch.py status` shows the queue and any error.
- `watch.py retry MSG_ID` redoes one item. **It pays again and posts again.**
- On some AMD computers, a new Linux kernel can crash the GPU. Ours (Ryzen AI Max+ 395, ROCm 7.1) crashed on kernel 7.0 and works on 6.17.
- Run the tests: `python -m unittest discover -s tests`. They use no network and cost nothing.
