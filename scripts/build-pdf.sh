#!/usr/bin/env bash
# Convert an Arabic (RTL) Markdown transcript to PDF via Pandoc -> HTML -> headless Chrome/Chromium/Edge.
#
# Usage:
#   scripts/build-pdf.sh <input.md> [-t "title"] [-c style.css]
#
# Example:
#   scripts/build-pdf.sh samples/barbahari/01/ai-studio/transcript.md -t "شرح السنة - المجلس الأول"
#
# Writes <name>.html and <name>.pdf next to the input file.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

input=""
title=""
css="$script_dir/style.css"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -t|--title) title="$2"; shift 2 ;;
    -c|--css)   css="$2";   shift 2 ;;
    -h|--help)  usage 0 ;;
    -*)         echo "Unknown option: $1" >&2; usage 1 ;;
    *)          input="$1"; shift ;;
  esac
done

[[ -n "$input" ]] || { echo "Error: no input file given." >&2; usage 1; }
[[ -f "$input" ]] || { echo "Error: input file not found: $input" >&2; exit 1; }
[[ -f "$css"   ]] || { echo "Error: CSS file not found: $css" >&2; exit 1; }

# --- Locate Pandoc ---
pandoc="$(command -v pandoc || true)"
[[ -n "$pandoc" ]] || { echo "Error: Pandoc not found. Install it (e.g. 'sudo apt install pandoc', or a .deb from https://github.com/jgm/pandoc/releases)." >&2; exit 1; }

# --- Locate a Chromium-based browser ---
browser=""
for b in "${BROWSER_BIN:-}" google-chrome google-chrome-stable chromium chromium-browser microsoft-edge microsoft-edge-stable; do
  [[ -n "$b" ]] || continue
  if command -v "$b" >/dev/null 2>&1; then browser="$(command -v "$b")"; break; fi
done
[[ -n "$browser" ]] || { echo "Error: no Chrome, Chromium or Edge found. Set BROWSER_BIN to its path." >&2; exit 1; }

input_abs="$(cd "$(dirname "$input")" && pwd)/$(basename "$input")"
css_abs="$(cd "$(dirname "$css")" && pwd)/$(basename "$css")"
base="${input_abs%.*}"
html_out="$base.html"
pdf_out="$base.pdf"
[[ -n "$title" ]] || title="$(basename "$base")"

echo "Pandoc:  $("$pandoc" --version | head -n1)"
echo "Browser: $("$browser" --version 2>/dev/null || echo "$browser")"

echo "[1/2] Markdown -> HTML ($html_out)"
"$pandoc" "$input_abs" -s -o "$html_out" \
  -V dir=rtl -V lang=ar \
  --css "$css_abs" --embed-resources \
  --metadata title="$title"

echo "[2/2] HTML -> PDF ($pdf_out)"
rm -f "$pdf_out"
profile="$(mktemp -d)"
trap 'rm -rf "$profile"' EXIT

# file:// URI with percent-encoding (paths may contain Arabic or spaces)
file_uri="$(python3 -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).as_uri())' "$html_out")"

"$browser" --headless --disable-gpu --no-pdf-header-footer \
  --user-data-dir="$profile" \
  --print-to-pdf="$pdf_out" \
  "$file_uri" >/dev/null 2>&1

[[ -f "$pdf_out" ]] || { echo "Error: browser did not produce $pdf_out" >&2; exit 1; }
printf 'Done: %s (%s KB)\n' "$pdf_out" "$(( $(stat -c %s "$pdf_out") / 1024 ))"
