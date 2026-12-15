#!/bin/sh
# Waits for a job started with bg.sh in the current folder: returns when the job ends or after <max> seconds
# (default 540, under the 10-minute limit of one Bash call), then prints whether it still runs and the end of its log.
# Call it again while it prints "still running".
#   sh bgwait.sh <name> [max seconds]
NAME="$1"; MAX="${2:-540}"
[ -n "$NAME" ] || { echo "usage: sh bgwait.sh <name> [max seconds]"; exit 1; }
PID=$(cat "$NAME.pid" 2>/dev/null)
i=0
while [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null && [ "$i" -lt "$MAX" ]; do sleep 5; i=$((i + 5)); done
if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then echo "$NAME: still running"; else echo "$NAME: finished"; fi
# Whisper and ffmpeg write progress into one line with \r: keep the last few pieces only
tail -c 600 "$NAME.log" 2>/dev/null | tr '\r' '\n' | grep -v '^ *$' | tail -4
