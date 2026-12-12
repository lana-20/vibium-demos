#!/bin/sh
# Does a main-thread stall before playback inflate listen's onset on this
# engine? Plays one clip on the page's own output context after blocking the
# main thread for BLOCK ms, and compares listen's onset with the page's own
# record of when the clip started.
#
#   tools/stall_probe.sh <block-ms> [rounds]
HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$HERE/demo.env"
BLOCK="$1"; ROUNDS="${2:-1}"
v() { "$VIBIUM" "$@"; }
PLAY="(async()=>{const c=__out(); const b=await (await fetch('clips/confirm_large_latte.wav')).arrayBuffer(); const buf=await c.decodeAudioData(b); const e=performance.now()+$BLOCK; while(performance.now()<e){} const s=c.createBufferSource(); s.buffer=buf; s.connect(c.destination); const at=performance.timeOrigin+performance.now(); s.start(); return String(Math.round(at))})()"
i=1
while [ "$i" -le "$ROUNDS" ]; do
  OUT=$(mktemp)
  v listen --json --timeout 15000 > "$OUT" 2>&1 &
  LP=$!
  sleep 1
  PLAYED=$(v eval "$PLAY")
  wait "$LP"
  python3 -I - "$OUT" "$PLAYED" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
r = d.get("result") or {}
print(json.dumps({"ok": d.get("ok"), "text": r.get("text"), "onsetMs": r.get("onsetMs"), "playedAt": int(sys.argv[2])}))
EOF
  rm -f "$OUT"
  i=$((i + 1))
done
