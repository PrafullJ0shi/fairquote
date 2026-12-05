#!/usr/bin/env bash
# Stop the watchdog first, then the bot (SIGTERM lets it cancel its resting orders).
MODE=${1:?paper or live}; STATE=${2:?state dir}
kill "$(cat "$STATE/watchdog-$MODE.pid")" 2>/dev/null
kill -TERM "$(cat "$STATE/bot-$MODE.pid")" 2>/dev/null
echo "stopped $MODE"
