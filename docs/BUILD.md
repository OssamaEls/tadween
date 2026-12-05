# The PDF

The service makes PDFs by itself. To make one by hand:

```bash
scripts/build-pdf-typst.sh lesson.md [-o out.pdf]
```

Pandoc turns the text into a [Typst](https://typst.app) document, and Typst makes the PDF: a cover page with the title, speaker and date, the text, then a table of contents with page numbers. It needs no browser and no internet.

- **Change the look:** edit `scripts/typst/template.typ` (paper, font, colours, cover, contents). The template was contributed by a brother who follows the channel.
- **Bigger and smaller text:** the transcripts mark it with `<span class="big">` and `<span class="small">`. `scripts/typst/spans.lua` keeps these sizes, which Pandoc would otherwise drop.
- **`unknown variable: blockquote`:** Pandoc is older than 3.2. See [SETUP](SETUP.md) for a newer one; the script uses `~/.local/opt/pandoc/bin/pandoc` if it is there, or set `PANDOC=/path/to/pandoc`.
- **Wrong font:** install Amiri (see [SETUP](SETUP.md)). `typst fonts | grep Amiri` should list it.

## Fallback: the browser build

If the Typst build fails, the service logs the error and uses the older build instead:

```bash
scripts/build-pdf.sh lesson.md -t "العنوان"
```

On Windows: `./scripts/build-pdf.ps1 lesson.md -Title "العنوان"`.

Pandoc turns the text into a web page, then Chrome, Chromium or Edge prints it as PDF. This PDF has no cover or contents.

- **Change the look:** edit `scripts/style.css` (paper size, font, colours).
- **Wrong font:** the Amiri font is downloaded each time. Check your internet connection.
- **Browser not found:** set `BROWSER_BIN=/path/to/browser`.
