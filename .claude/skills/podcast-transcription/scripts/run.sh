#!/bin/sh
# Starts transcription of every downloaded episode that has no raw transcript yet, one at a time, in download order
# (jobs/order.txt, details in queue.sh). Episodes downloaded after the start are picked up by the queue itself.
# The process is detached from Claude (setsid + nohup) and survives an app restart; caffeinate keeps the Mac awake.
# Running it again continues from the first episode without a transcript; needed only if the queue has finished.
#   sh run.sh [--lang en] [--prompt "names and terms"]
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
CACHE="$HOME/Library/Caches/podcast-transcription"
mkdir -p "$CACHE/raw" "$CACHE/jobs"
PID="$CACHE/jobs/queue.pid"
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
  echo "already running (pid $(cat "$PID")), the queue will pick up new episodes itself, see sh status.sh"; exit 0
fi
nohup perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' \
  caffeinate -i sh "$HERE/queue.sh" "$@" > "$CACHE/jobs/queue.log" 2>&1 < /dev/null &
echo $! > "$PID"
echo "started (pid $!)"
