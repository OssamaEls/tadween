# The PDF

The service makes PDFs by itself. To make one by hand:

```bash
scripts/build-pdf.sh lesson.md -t "العنوان"
```

On Windows: `./scripts/build-pdf.ps1 lesson.md -Title "العنوان"`.

Pandoc turns the text into a web page, then Chrome, Chromium or Edge prints it as PDF. A browser is used because it shapes Arabic correctly.

- **Change the look:** edit `scripts/style.css` (paper size, font, colours).
- **Wrong font:** the Amiri font is downloaded each time. Check your internet connection.
- **Browser not found:** set `BROWSER_BIN=/path/to/browser`.
