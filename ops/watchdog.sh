#!/usr/bin/env bash
# Keep fairquote running: restart it when the process dies or its journal goes quiet.
# usage: ops/watchdog.sh paper|live CONFIG
# Start detached:  setsid nohup ops/watchdog.sh live /path/fairquote.toml >/dev/null 2>&1 &
set -u
MODE=${1:?paper or live}; CFG=${2:?config path}
STATE=$(python3 -c "import tomllib,sys;print(tomllib.load(open(sys.argv[1],'rb'))['fairvenue']['state_dir'])" "$CFG")
mkdir -p "$STATE"
PIDF="$STATE/bot-$MODE.pid"; LOG="$STATE/watchdog-$MODE.log"; JOURNAL="$STATE/$MODE.jsonl"
BIN=${FAIRQUOTE_BIN:-fairquote}
STALE=${FAIRQUOTE_STALE_SECONDS:-300}
echo $$ > "$STATE/watchdog-$MODE.pid"
extra=(); [ "$MODE" = live ] && extra=(--i-understand-this-signs-orders)
log(){ echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
start(){
  nohup "$BIN" "$MODE" -c "$CFG" "${extra[@]}" >> "$STATE/bot-$MODE.out" 2>&1 &
  echo $! > "$PIDF"; log "started pid $!"
}
log "watchdog up (pid $$, mode $MODE)"
while true; do
  pid=$(cat "$PIDF" 2>/dev/null || echo 0)
  if [ "${pid:-0}" -le 1 ] || ! kill -0 "$pid" 2>/dev/null; then
    log "bot not running, starting"; start
  elif [ -f "$JOURNAL" ] && [ $(( $(date +%s) - $(stat -c %Y "$JOURNAL") )) -gt "$STALE" ]; then
    log "journal quiet for more than ${STALE}s, restarting pid $pid"
    kill -TERM "$pid"; sleep 20; kill -0 "$pid" 2>/dev/null && kill -KILL "$pid"
    start
  fi
  sleep 30
done
