#!/usr/bin/env bash
# One-line health check: processes alive, last journal write, today's PnL so far.
MODE=${1:-live}; STATE=${2:?state dir}
for p in watchdog-$MODE bot-$MODE; do
  pid=$(cat "$STATE/$p.pid" 2>/dev/null); kill -0 "$pid" 2>/dev/null && echo "$p up ($pid)" || echo "$p DOWN"
done
J="$STATE/$MODE.jsonl"
[ -f "$J" ] && echo "journal age $(( $(date +%s) - $(stat -c %Y "$J") ))s" && grep '"equity"' "$J" | tail -1
