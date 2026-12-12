#!/bin/sh
# A/B: does the page's animation load clip the greeting and slow the reply
# under recording? Alternates "normal" and "calm" (all animations off).
#
#   tools/motion_ab.sh [pairs]
HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$HERE/demo.env"
export VIBIUM_ENGINE=firefox
PAIRS="${1:-3}"
v() { "$VIBIUM" "$@"; }
CALM="(()=>{const s=document.createElement('style');s.textContent='*,*::before,*::after{animation:none!important;transition:none!important}';document.head.append(s);return 'calm'})()"
TMP=$(mktemp -d)
i=1
while [ "$i" -le "$PAIRS" ]; do
  for arm in normal calm; do
    v go "http://127.0.0.1:8765/" >/dev/null
    v wait fn "window.juniper.ready" --timeout 120s >/dev/null
    [ "$arm" = calm ] && v eval "$CALM" >/dev/null
    v record start --video --screenshots=false -o "$TMP/r.zip" >/dev/null
    sleep 1
    v click '[data-testid=talk]' >/dev/null
    g=$(v listen 2>&1 | head -1)
    v say "Hi, can I get a large latte, please?" >/dev/null
    lat=$(v listen --json 2>&1 | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print((d.get("result") or {}).get("latencyMs"))')
    v record stop -o "$TMP/r.zip" >/dev/null
    printf '%-6s greeting: %-48s reply latencyMs: %s\n' "$arm" "$g" "$lat"
  done
  i=$((i + 1))
done
rm -rf "$TMP"
