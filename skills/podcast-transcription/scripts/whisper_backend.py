# Whisper on any machine: mlx-whisper on a Mac with Apple Silicon, faster-whisper everywhere else
# (Linux, Windows, Intel Mac; an NVIDIA GPU with CUDA 12 is used if present, otherwise the CPU).
# The same file sits in the scripts/ folder of both skills (podcast-transcription and podcast-editing).
#   WHISPER_BACKEND=mlx|faster  - force a backend (default: mlx if it can be imported on Apple Silicon)
#   WHISPER_MODEL=<name>        - another model, e.g. small or medium on a slow CPU (default: large-v3-turbo)
#   WHISPER_DEVICE=cpu|cuda     - faster-whisper only (default: cuda if it works, otherwise cpu)
# transcribe() returns {"language": ..., "segments": [{"start", "end", "text", "words": [{"word", "start", "end", "probability"}]}]}
import os, platform, shutil, sys

MLX_MODELS = {"large-v3-turbo": "mlx-community/whisper-large-v3-turbo", "turbo": "mlx-community/whisper-large-v3-turbo",
              "large-v3": "mlx-community/whisper-large-v3-mlx", "medium": "mlx-community/whisper-medium-mlx",
              "small": "mlx-community/whisper-small-mlx", "base": "mlx-community/whisper-base-mlx",
              "tiny": "mlx-community/whisper-tiny-mlx"}


def backend():
    b = os.environ.get("WHISPER_BACKEND", "").lower()
    if b in ("mlx", "faster"):
        return b
    if sys.platform == "darwin" and platform.machine() == "arm64":
        try:
            import mlx_whisper  # noqa: F401
            return "mlx"
        except ImportError:
            pass
    return "faster"


def model_name(model, b):
    """A short name (large-v3-turbo, small, ...) or a full Hugging Face repo, mapped to what the backend expects."""
    model = model or os.environ.get("WHISPER_MODEL") or "large-v3-turbo"
    if b == "mlx":
        return MLX_MODELS.get(model, model)
    if model.startswith("mlx-community/"):  # a model name left from an mlx setup
        model = model.split("/", 1)[1].replace("whisper-", "").replace("-mlx", "")
    return model


def _ensure_ffmpeg():
    """mlx-whisper decodes files by calling ffmpeg by name: put the ffmpeg from setup.sh on PATH if there is none."""
    if shutil.which("ffmpeg"):
        return
    for p in (os.environ.get("FFMPEG"), os.path.join(sys.prefix, "bin", "ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/bin/ffmpeg")):
        if p and os.path.exists(p):
            os.environ["PATH"] = os.path.dirname(p) + os.pathsep + os.environ.get("PATH", "")
            return


def _ffmpeg():
    for p in (os.environ.get("FFMPEG"), os.path.join(sys.prefix, "bin", "ffmpeg"),
              os.path.join(sys.prefix, "Scripts", "ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


def load_audio(path):
    """Any audio or video file -> float32 mono 16 kHz, decoded by ffmpeg (as mlx-whisper does it): faster-whisper's own
    decoder depends on the PyAV version (PyAV 19 broke faster-whisper 1.2.1)."""
    import subprocess
    import numpy as np
    r = subprocess.run([_ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-i", path,
                        "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg could not read {path}: {r.stderr.decode(errors='replace')[-500:]}")
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768


class Whisper:
    """Load the model once and transcribe many pieces (regap.py) or one file (tr.py, trw.py)."""

    def __init__(self, model=None):
        self.b = backend()
        self.model = model_name(model, self.b)
        self.fw = None
        if self.b == "mlx":
            _ensure_ffmpeg()
        if self.b == "faster":
            self._load(os.environ.get("WHISPER_DEVICE", "auto"))

    def _load(self, device):
        from faster_whisper import WhisperModel
        self.device = device
        self.fw = WhisperModel(self.model, device=device, compute_type="auto")

    def transcribe(self, audio, language=None, prompt=None, words=False, progress=False, condition=True):
        """audio: a file path or a float32 numpy array at 16 kHz. condition=False: each window is decoded without the
        text of the previous one (fewer repeated loops on long noisy tracks)."""
        if self.b == "mlx":
            import mlx_whisper
            r = mlx_whisper.transcribe(audio, path_or_hf_repo=self.model, language=language,
                                       initial_prompt=prompt or None, word_timestamps=words,
                                       condition_on_previous_text=condition,
                                       verbose=False if progress else None)
            return {"language": r.get("language", language),
                    "segments": [{"start": s["start"], "end": s["end"], "text": s["text"],
                                  "words": [{"word": w["word"], "start": w["start"], "end": w["end"],
                                             "probability": w.get("probability", 0)} for w in s.get("words", [])]}
                                 for s in r["segments"]]}
        try:
            return self._faster(audio, language, prompt, words, progress, condition)
        except RuntimeError as e:  # a GPU was found, but the CUDA or cuDNN libraries are missing
            if self.device == "cpu" or not any(k in str(e).lower() for k in ("cuda", "cublas", "cudnn")):
                raise
            print(f"GPU failed ({e}), switching to CPU", file=sys.stderr)
            self._load("cpu")
            return self._faster(audio, language, prompt, words, progress, condition)

    def _faster(self, audio, language, prompt, words, progress, condition):
        if isinstance(audio, str):
            audio = load_audio(audio)
        segs, info = self.fw.transcribe(audio, language=language, initial_prompt=prompt or None,
                                        word_timestamps=words, beam_size=5,
                                        condition_on_previous_text=condition)
        out, total = [], getattr(info, "duration", 0) or 0
        for s in segs:
            out.append({"start": s.start, "end": s.end, "text": s.text,
                        "words": [{"word": w.word, "start": w.start, "end": w.end, "probability": w.probability}
                                  for w in (s.words or [])]})
            if progress and total:
                print(f"\r{min(100, s.end / total * 100):5.1f}% {s.end:.0f}/{total:.0f} s", end="", file=sys.stderr, flush=True)
        if progress:
            print(file=sys.stderr)
        return {"language": info.language if language is None else language, "segments": out}
