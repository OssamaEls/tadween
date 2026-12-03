#!/usr/bin/env bash
# Run the local speech models on lecture 1 and write a scoreboard.
# Usage: benchmark/scripts/run_local_asr_bench.sh AUDIO.mp3 OUT_DIR [ENGINE...]
# Engines: whisper whisper-glossary cohere omni omni-glossary   (default: cohere)
# omni needs a llama-server on port 8080. PYTHON=... picks the interpreter. LIMIT=3 = first 3 pieces only.
set -euo pipefail
AUDIO=$(realpath "${1:?audio file}"); mkdir -p "${2:?output folder}"; OUT=$(realpath "$2"); shift 2
cd "$(dirname "$0")/../.."
ENGINES=("$@"); [ ${#ENGINES[@]} -eq 0 ] && ENGINES=(cohere)
PY=${PYTHON:-python3}; G=benchmark/glossary.txt; hyps=()
for e in "${ENGINES[@]}"; do
  args=(); [[ $e == *-glossary ]] && args=(--glossary "$G")
  $PY scripts/local_asr_transcribe.py "${e%-glossary}" "$AUDIO" "$OUT/$e" ${LIMIT:+--limit "$LIMIT"} "${args[@]}"
  hyps+=("$e=$OUT/$e/transcript.md")
done
L=benchmark/lecture-01
$PY benchmark/scripts/asr_scoreboard.py --ref jais=$L/local/jais/transcript.md \
  --ref hydrogen=$L/hydrogen/transcript.md --glossary "$G" --out "$OUT/scoreboard.md" "${hyps[@]}"
