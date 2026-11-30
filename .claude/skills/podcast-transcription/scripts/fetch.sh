#!/bin/sh
# Downloads the audio of an episode as mp3 together with metadata (<name>.info.json: title, channel, date,
# description with the timeline).
#   sh fetch.sh <url> <name>        name like 2026-04-some-show-episode
# The url is YouTube, a podcast page, or a direct link to an audio file (for example, an enclosure from an RSS feed).
set -e
ENV="$HOME/.local/whisper-env"
AUDIO="$HOME/Library/Caches/podcast-transcription/audio"
mkdir -p "$AUDIO"
URL="$1"; NAME="$2"
[ -n "$NAME" ] || { echo "usage: sh fetch.sh <url> <name>"; exit 1; }
# The transcription queue follows the order of this file (see queue.sh): the name is appended once the episode is downloaded.
ORDER="$HOME/Library/Caches/podcast-transcription/jobs/order.txt"
register() { mkdir -p "$(dirname "$ORDER")"; grep -qxF "$NAME" "$ORDER" 2>/dev/null || echo "$NAME" >> "$ORDER"; }
[ -s "$AUDIO/$NAME.mp3" ] && { register; echo "already there: $AUDIO/$NAME.mp3"; exit 0; }
PATH="$ENV/bin:$PATH" "$ENV/bin/python" -m yt_dlp -q --no-playlist -x --audio-format mp3 --audio-quality 5 \
  --write-info-json -o "$AUDIO/$NAME.%(ext)s" "$URL"
register
[ -f "$AUDIO/$NAME.info.json" ] && "$ENV/bin/python" - "$AUDIO/$NAME.info.json" <<'PY'
# A YouTube info.json holds hundreds of kilobytes of formats and thumbnails; keep what the transcript header needs.
import json,sys
p=sys.argv[1]; i=json.load(open(p))
keep={k:i.get(k) for k in ("title","channel","uploader","upload_date","duration_string","webpage_url","description")}
json.dump(keep,open(p,"w"),ensure_ascii=False,indent=1)
PY
"$ENV/bin/ffmpeg" -i "$AUDIO/$NAME.mp3" 2>&1 | grep -o "Duration: [0-9:]*" | sed "s|^|$NAME: |"
