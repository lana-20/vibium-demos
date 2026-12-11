#!/bin/sh
# Render Juniper's replies from site/lines.js with Piper's en_US-ljspeech-high
# voice (LJ Speech, public domain). Writes site/clips/<name>.wav.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
VOICE="$HERE/build/voices/en_US-ljspeech-high.onnx"
PY="$HERE/.venv-piper/bin/python"
BASE=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/high
mkdir -p "$HERE/build/voices" "$HERE/site/clips"
[ -f "$VOICE" ] || curl -fsSL -o "$VOICE" "$BASE/en_US-ljspeech-high.onnx"
[ -f "$VOICE.json" ] || curl -fsSL -o "$VOICE.json" "$BASE/en_US-ljspeech-high.onnx.json"
node --input-type=module -e "
import { LINES } from '$HERE/site/lines.js';
for (const [k, v] of Object.entries(LINES)) console.log(k + '\t' + v);
" | while IFS="$(printf '\t')" read -r name text; do
  printf '%s\n' "$text" | "$PY" -m piper -m "$VOICE" -f "$HERE/site/clips/$name.wav" >/dev/null 2>&1
  echo "$name"
done
