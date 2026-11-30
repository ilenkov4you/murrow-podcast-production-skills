#!/bin/sh
# Internal script of run.sh: transcribes audio/*.mp3 into raw/*.json one by one.
# Order - as in jobs/order.txt (fetch.sh appends the name on download; the file can be edited by hand),
# episodes not in it come after, alphabetically. The queue is rebuilt after every episode,
# so episodes downloaded meanwhile are picked up. An episode that failed is skipped until the end of this run.
HERE="$(cd "$(dirname "$0")" && pwd)"
ENV="$HOME/.local/whisper-env"
CACHE="$HOME/Library/Caches/podcast-transcription"
ORDER="$CACHE/jobs/order.txt"
export PATH="$ENV/bin:$PATH"   # mlx-whisper calls ffmpeg by name
FAILED="|"

# Prints the name of the next episode: has an mp3, has no raw transcript, has not failed in this run.
next() {
  if [ -f "$ORDER" ]; then
    while IFS= read -r n; do
      [ -n "$n" ] && [ -f "$CACHE/audio/$n.mp3" ] && [ ! -s "$CACHE/raw/$n.json" ] || continue
      case "$FAILED" in *"|$n|"*) continue ;; esac
      echo "$n"; return
    done < "$ORDER"
  fi
  for f in "$CACHE"/audio/*.mp3; do
    [ -f "$f" ] || continue
    n=$(basename "$f" .mp3)
    [ -s "$CACHE/raw/$n.json" ] && continue
    case "$FAILED" in *"|$n|"*) continue ;; esac
    echo "$n"; return
  done
}

while n=$(next) && [ -n "$n" ]; do
  echo "$(date '+%H:%M') start $n"
  "$ENV/bin/python" -I "$HERE/tr.py" "$CACHE/audio/$n.mp3" "$CACHE/raw/$n.json" "$@" 2> "$CACHE/jobs/$n.log" \
    || { echo "$(date '+%H:%M') ERROR $n, see jobs/$n.log"; FAILED="$FAILED$n|"; continue; }
  echo "$(date '+%H:%M') done $n"
done
echo "$(date '+%H:%M') all done"
