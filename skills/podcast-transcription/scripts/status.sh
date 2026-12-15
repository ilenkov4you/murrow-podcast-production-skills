#!/bin/sh
# Shows which episodes are downloaded, which are transcribed and how the current one is going.
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/common.sh"
PID="$CACHE/jobs/queue.pid"
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then echo "transcription running"; else echo "transcription not running"; fi
for f in "$CACHE"/audio/*.mp3; do
  [ -f "$f" ] || continue
  n=$(basename "$f" .mp3)
  if [ -s "$CACHE/raw/$n.json" ]; then echo "$n: done"
  elif [ -f "$CACHE/jobs/$n.log" ]; then
    echo "$n: $(tail -c 400 "$CACHE/jobs/$n.log" | tr '\r' '\n' | grep -E '%|Error' | tail -1)"
  else echo "$n: queued"; fi
done
