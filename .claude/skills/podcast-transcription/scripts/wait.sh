#!/bin/sh
# Waits until the transcript of an episode appears (or until the whole queue finishes) and prints the status.
# Run it through Bash with run_in_background. If Claude restarts, the wait is lost, but the transcription goes on.
#   sh wait.sh [name]
HERE="$(cd "$(dirname "$0")" && pwd)"
CACHE="$HOME/Library/Caches/podcast-transcription"
PID="$CACHE/jobs/queue.pid"
while [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; do
  [ -n "$1" ] && [ -s "$CACHE/raw/$1.json" ] && break
  sleep 20
done
sh "$HERE/status.sh"
