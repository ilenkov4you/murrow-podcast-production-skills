#!/bin/sh
# Starts a long job (Whisper, a build, sync.py) in the background: detached from Claude so it survives the end of the
# session, with the machine kept awake (caffeinate on macOS, systemd-inhibit on Linux where it works), the output in
# <name>.log and the process id in <name>.pid in the current folder. Wait for it with bgwait.sh.
#   sh bg.sh <name> <command> [args ...]
#   e.g. sh $S/bg.sh whisper $PY $S/trw.py interview-16k.wav words.json --lang en --prompt "Jane Example"
NAME="$1"; shift
[ -n "$NAME" ] && [ -n "$1" ] || { echo "usage: sh bg.sh <name> <command> [args ...]"; exit 1; }
if command -v caffeinate >/dev/null 2>&1; then set -- caffeinate -i "$@"
elif command -v systemd-inhibit >/dev/null 2>&1 && systemd-inhibit --what=idle:sleep --who=podcast-editing --why=check true >/dev/null 2>&1; then
  set -- systemd-inhibit --what=idle:sleep --who=podcast-editing --why="$NAME" "$@"
fi
if command -v setsid >/dev/null 2>&1; then set -- setsid "$@"
elif command -v perl >/dev/null 2>&1; then set -- perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' "$@"
fi
nohup "$@" > "$NAME.log" 2>&1 < /dev/null &
echo $! > "$NAME.pid"
echo "started $NAME (pid $!), log: $NAME.log; wait with: sh bgwait.sh $NAME"
