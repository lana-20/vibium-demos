#!/bin/sh
# Talk to Juniper with Vibium's say and listen, and check what it says back.
#
#   ./run.sh [url]          default: http://127.0.0.1:8765/
#
# Four scenes: the happy path, then three planted bugs that a screenshot
# test passes and an ear catches. Prints a transcript; exits 0 when every
# check came out as the scene expects.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/demo.env"
export VIBIUM_ENGINE="${VIBIUM_ENGINE:-firefox}"
URL="${1:-http://127.0.0.1:8765/}"
# Measured 2026-12-11: the working agent replied in 2.3–3.1 s, the slow bug
# in 5.0–5.6 s. 4 s splits them with about a second of margin either way.
BUDGET_MS=4000
FAILED=0

v() { "$VIBIUM" "$@"; }
now() { perl -MTime::HiRes=time -e 'printf "%d\n", time*1000'; }
# With REC set, each scene is recorded to $REC/sceneN.zip and each command's
# start and end (epoch ms) are logged to $REC/sceneN.steps.
REC="${REC:-}"
SCENE=0
STEPS=/dev/null
CMD_T0=0
show() { CMD_T0=$(now); printf '$ vibium %s\n' "$*"; CMD="$*"; }
done_cmd() { printf '%s\t%s\t%s\n' "$CMD_T0" "$(now)" "$CMD" >> "$STEPS"; }
run() { show "$@"; v "$@" 2>&1 | sed 's/^/  /'; done_cmd; }
field() { python3 -I -c 'import json,sys
d=json.load(sys.stdin); r=d.get("result") or {}
e=d.get("error") or {}
msg=e.get("message", e) if isinstance(e, dict) else e
print(r.get(sys.argv[1], "") if d.get("ok") else ("(nothing) " + str(msg) if sys.argv[1] == "text" else ""))' "$1"; }

hear() {
  show listen --json
  OUT=$(v listen --json 2>&1)
  done_cmd
  report
}

report() {
  HEARD=$(printf '%s' "$OUT" | field text)
  LAT=$(printf '%s' "$OUT" | field latencyMs)
  printf '  heard: %s\n' "$HEARD"
  [ -n "$LAT" ] && printf '  latency: %s ms\n' "$LAT"
}

check() {
  # check <label> <expected: pass|fail> <condition exit code>
  if [ "$3" -eq 0 ]; then got=pass; else got=fail; fi
  if [ "$got" = "$2" ]; then mark=ok; else mark=UNEXPECTED; FAILED=1; fi
  printf '  check %-44s %s (%s)\n' "$1" "$got" "$mark"
}

has() { printf '%s' "$HEARD" | grep -qiE "$1"; }
fast() { [ -n "$LAT" ] && [ "${LAT%.*}" -le "$BUDGET_MS" ]; }

close_scene() {
  [ -n "$REC" ] && [ "$SCENE" -gt 0 ] && { sleep 1; v record stop -o "$REC/scene$SCENE.zip" >/dev/null; }
  return 0
}

open() {
  close_scene
  SCENE=$((SCENE + 1))
  echo
  echo "## $1"
  v go "$2" >/dev/null
  v wait fn "window.juniper.ready" --timeout 120s >/dev/null
  if [ -n "$REC" ]; then
    mkdir -p "$REC"
    STEPS="$REC/scene$SCENE.steps"
    : > "$STEPS"
    v record start --video --screenshots=false -o "$REC/scene$SCENE.zip" >/dev/null
    sleep 1
  fi
  printf '$ vibium go %s\n' "$2"
  run click '[data-testid=talk]'
  hear
}

open "1. The happy path" "$URL"
check "greeting heard" pass "$(has 'welcome to juniper'; echo $?)"
run say "Hi, can I get a large latte, please?"
hear
check "reply says 'large latte'" pass "$(has 'large latte'; echo $?)"
check "reply within ${BUDGET_MS} ms" pass "$(fast; echo $?)"
run text '[data-testid=items]'
run say "That's all, thanks."
hear
check "order confirmed out loud" pass "$(has 'order is in'; echo $?)"
run text '[data-testid=orderState]'

open "2. The silent agent (?bug=silent)" "${URL}?bug=silent"
run say "Hi, can I get a large latte, please?"
hear
run text '[data-testid=log] li.agent:last-child'
check "screen shows the reply" pass "$(v text '[data-testid=log]' | grep -qi 'one large latte'; echo $?)"
check "reply heard" fail "$(has 'large latte'; echo $?)"

open "3. Screen and voice disagree (?bug=mismatch)" "${URL}?bug=mismatch"
run say "Hi, can I get a large latte, please?"
hear
run text '[data-testid=items]'
check "screen says 'large latte'" pass "$(v text '[data-testid=items]' | grep -qi 'large latte'; echo $?)"
check "voice says 'small latte', screen says 'large latte'" fail "$(has 'large latte'; echo $?)"

open "4. The slow agent (?bug=slow)" "${URL}?bug=slow"
run say "Hi, can I get a large latte, please?"
hear
check "reply says 'large latte'" pass "$(has 'large latte'; echo $?)"
check "reply within ${BUDGET_MS} ms" fail "$(fast; echo $?)"

close_scene
echo
[ "$FAILED" -eq 0 ] && echo "Every check came out as expected." || echo "Some checks did not come out as expected."
exit "$FAILED"
