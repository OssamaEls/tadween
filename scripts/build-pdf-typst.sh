#!/usr/bin/env bash
# Convert an Arabic (RTL) Markdown transcript to PDF via Pandoc -> Typst (no browser, no network).
# Cover page, table of contents and page numbers come from scripts/typst/template.typ.
#
# Usage:
#   scripts/build-pdf-typst.sh <input.md> [-o out.pdf] [-t "title"]
#
# Writes <name>.pdf next to the input unless -o is given. Needs pandoc >= 3.2
# (set PANDOC=/path/to/pandoc), typst >= 0.13, and the Amiri font installed.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

input="" out="" title=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--output) out="$2";   shift 2 ;;
    -t|--title)  title="$2"; shift 2 ;;
    -h|--help)   usage 0 ;;
    -*)          echo "Unknown option: $1" >&2; usage 1 ;;
    *)           input="$1"; shift ;;
  esac
done
[[ -n "$input" && -f "$input" ]] || { echo "Error: input file not found: ${input:-<none>}" >&2; usage 1; }
[[ -n "$out" ]] || out="${input%.*}.pdf"

# Prefer a recent pandoc: the Typst writer before 3.2 emits #blockquote, which typst rejects.
pandoc="${PANDOC:-}"
if [[ -z "$pandoc" ]]; then
  for p in "$HOME/.local/opt/pandoc/bin/pandoc" pandoc; do
    command -v "$p" >/dev/null 2>&1 && { pandoc="$(command -v "$p")"; break; }
  done
fi
typst="$(command -v typst || echo "$HOME/.local/bin/typst")"
[[ -n "$pandoc" ]] || { echo "Error: pandoc not found" >&2; exit 1; }
[[ -x "$typst" ]]  || { echo "Error: typst not found" >&2; exit 1; }

tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
meta=()
[[ -n "$title" ]] && meta=(--metadata "title=$title")

"$pandoc" "$input" -f markdown -t typst \
  --template "$script_dir/typst/template.typ" \
  --lua-filter "$script_dir/typst/spans.lua" \
  "${meta[@]}" -o "$tmp/doc.typ"
"$typst" compile "$tmp/doc.typ" "$out"
printf 'Done: %s (%s KB)\n' "$out" "$(( $(stat -c %s "$out") / 1024 ))"
