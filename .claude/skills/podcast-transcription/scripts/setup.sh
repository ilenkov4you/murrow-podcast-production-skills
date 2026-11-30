#!/bin/sh
# Installs the transcription environment in ~/.local/whisper-env: mlx-whisper, yt-dlp and ffmpeg
# (from imageio-ffmpeg, no Homebrew needed). Running it again does no harm and updates the packages.
# The whisper-large-v3-turbo model (1.5 GB) is downloaded on the first transcription into ~/.cache/huggingface.
set -e
ENV="$HOME/.local/whisper-env"
BOOT="$HOME/.local/whisper-boot"
# The system Python on macOS may be too old, so install uv and get Python 3.12 through it.
[ -x "$BOOT/bin/uv" ] || { python3 -m venv "$BOOT" && "$BOOT/bin/pip" install -q uv; }
[ -x "$ENV/bin/python" ] || "$BOOT/bin/uv" venv --python 3.12 "$ENV"
"$BOOT/bin/uv" pip install -q --python "$ENV/bin/python" -U mlx-whisper yt-dlp imageio-ffmpeg
FF=$("$ENV/bin/python" -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
ln -sf "$FF" "$ENV/bin/ffmpeg"
"$ENV/bin/python" -c "import mlx_whisper, yt_dlp; print('environment ready:', '$ENV')"
