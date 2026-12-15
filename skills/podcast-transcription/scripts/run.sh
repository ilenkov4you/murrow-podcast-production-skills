#!/bin/sh
# Starts transcription of every downloaded episode that has no raw transcript yet, one at a time, in download order
# (jobs/order.txt, details in queue.sh). Episodes downloaded after the start are picked up by the queue itself.
# The process is detached from Claude (setsid + nohup) and survives an app restart; caffeinate (macOS) or
# systemd-inhibit (Linux, where the session may take the lock: not on servers and CI) keeps the machine awake.
# Running it again continues from the first episode without a transcript; needed only if the queue has finished.
#   sh run.sh [--lang en] [--prompt "names and terms"] [--model small]
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/common.sh"
mkdir -p "$CACHE/raw" "$CACHE/jobs"
PID="$CACHE/jobs/queue.pid"   # written by queue.sh itself
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
  echo "already running (pid $(cat "$PID")), the queue will pick up new episodes itself, see sh status.sh"; exit 0
fi
set -- "$HERE/queue.sh" "$@"
if command -v caffeinate >/dev/null 2>&1; then set -- caffeinate -i sh "$@"
elif command -v systemd-inhibit >/dev/null 2>&1 && systemd-inhibit --what=idle:sleep --who=podcast-transcription --why=check true >/dev/null 2>&1; then
  set -- systemd-inhibit --what=idle:sleep --who=podcast-transcription --why=transcription sh "$@"
else set -- sh "$@"; fi
if command -v setsid >/dev/null 2>&1; then set -- setsid "$@"
elif command -v perl >/dev/null 2>&1; then set -- perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' "$@"; fi
rm -f "$PID"
nohup "$@" > "$CACHE/jobs/queue.log" 2>&1 < /dev/null &
for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PID" ] && break; sleep 1; done
echo "started (pid $(cat "$PID" 2>/dev/null || echo $!)), log: $CACHE/jobs/queue.log"
