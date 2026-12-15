# Shared settings of the transcription scripts (sourced by the other .sh files, not run by itself).
# The environment from setup.sh: bin/ on macOS and Linux, Scripts/ on Windows (Git Bash).
ENV="$HOME/.local/whisper-env"
if [ -x "$ENV/Scripts/python.exe" ]; then BIN="$ENV/Scripts"; PY="$BIN/python.exe"; else BIN="$ENV/bin"; PY="$BIN/python"; fi
# Working files (audio, raw transcripts, logs): PODCAST_CACHE if set, otherwise ~/Library/Caches on macOS
# and ~/.cache (or XDG_CACHE_HOME) on Linux and Windows. check.py follows the same rule.
if [ -n "$PODCAST_CACHE" ]; then CACHE="$PODCAST_CACHE"
elif [ "$(uname -s)" = Darwin ]; then CACHE="$HOME/Library/Caches/podcast-transcription"
else CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/podcast-transcription"; fi
