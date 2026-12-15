#!/bin/sh
# Installs the transcription environment in ~/.local/whisper-env: Whisper, yt-dlp and ffmpeg
# (from imageio-ffmpeg, no Homebrew or apt needed). Running it again does no harm and updates the packages.
# Whisper: mlx-whisper on a Mac with Apple Silicon, faster-whisper on Linux, Windows (Git Bash or WSL) and Intel Macs;
# faster-whisper uses an NVIDIA GPU if CUDA 12 and cuDNN 9 are installed, otherwise the CPU.
# The large-v3-turbo model (1.5 GB) is downloaded on the first transcription into ~/.cache/huggingface.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/common.sh"
BOOT="$HOME/.local/whisper-boot"
# uv gives Python 3.12 even where the system Python is old (macOS) or missing.
UV=$(command -v uv 2>/dev/null || true)
for b in "$BOOT/bin/uv" "$BOOT/Scripts/uv.exe"; do [ -z "$UV" ] && [ -x "$b" ] && UV="$b"; done
if [ -z "$UV" ]; then
  P=""
  for c in python3 python py; do
    command -v $c >/dev/null 2>&1 && $c -c "import venv" >/dev/null 2>&1 && { P=$c; break; }
  done
  [ -n "$P" ] || { echo "Python 3 is needed to install uv (python.org), or install uv itself (docs.astral.sh/uv)"; exit 1; }
  "$P" -m venv "$BOOT"
  if [ -x "$BOOT/bin/pip" ]; then "$BOOT/bin/pip" install -q uv; UV="$BOOT/bin/uv"
  else "$BOOT/Scripts/pip.exe" install -q uv; UV="$BOOT/Scripts/uv.exe"; fi
fi
[ -x "$PY" ] || { "$UV" venv --python 3.12 "$ENV"; . "$HERE/common.sh"; }
case "$WHISPER_BACKEND" in  # WHISPER_BACKEND=faster on an Apple Silicon Mac installs faster-whisper instead
  mlx) W=mlx-whisper ;; faster) W=faster-whisper ;;
  *) if [ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ]; then W=mlx-whisper; else W=faster-whisper; fi ;;
esac
"$UV" pip install -q --python "$PY" -U $W yt-dlp imageio-ffmpeg numpy
FF=$("$PY" -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
case "$PY" in *.exe) cp -f "$FF" "$BIN/ffmpeg.exe" ;; *) ln -sf "$FF" "$BIN/ffmpeg" ;; esac
"$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); import yt_dlp, whisper_backend as w; print('environment ready:', sys.prefix, '- Whisper:', w.backend())" "$HERE"
