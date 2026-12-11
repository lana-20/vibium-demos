#!/bin/sh
# Run the four scenes with Vibium recording video, then give each recording
# its sound: what the page played and what say sent.
#
#   ./record.sh [url]
#
# Writes evidence/record/sceneN.zip, sceneN.steps (each command's start and
# end, epoch ms), sceneN.mp4, and transcript.txt. Firefox only: Chrome has
# no BiDi screencast yet.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/evidence/record"
rm -rf "$OUT"
mkdir -p "$OUT"
status=0
VIBIUM_ENGINE=firefox REC="$OUT" "$HERE/run.sh" "$@" | tee "$OUT/transcript.txt" || status=$?
for z in "$OUT"/scene*.zip; do
  python3 -I "$HERE/tools/mix.py" "$z" "${z%.zip}.mp4"
done
exit "$status"
