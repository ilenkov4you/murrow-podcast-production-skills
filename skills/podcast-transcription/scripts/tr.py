# Transcribes one audio file with local Whisper and writes the segments to JSON.
# mlx-whisper on a Mac with Apple Silicon, faster-whisper on Linux, Windows and Intel Macs (whisper_backend.py).
#   python tr.py <audio> <out.json> [--lang en] [--prompt "names and terms"] [--model small]
# --lang: Whisper language code (en, ru, de, ...). Default: the WHISPER_LANG environment variable, otherwise
#   Whisper detects the language itself. The language is saved in the output ("language"); check.py uses it.
# --prompt: names and terms Whisper should spell right, e.g. "Podcast. Jane Example, Acme Books, The Paper Garden."
# --model: large-v3-turbo by default (or the WHISPER_MODEL environment variable); small or medium on a slow CPU.
# Progress is printed to stderr; run.sh writes it to the job log.
import sys, json, argparse, os
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from whisper_backend import Whisper
a = argparse.ArgumentParser()
a.add_argument("src"); a.add_argument("out")
a.add_argument("--lang", default=os.environ.get("WHISPER_LANG") or None)
a.add_argument("--prompt", default="")
a.add_argument("--model", default=None)
o = a.parse_args()
r = Whisper(o.model).transcribe(o.src, language=o.lang, prompt=o.prompt, progress=True)
tmp = o.out + ".tmp"
json.dump({"language": r["language"],
           "segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in r["segments"]]},
          open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
os.replace(tmp, o.out)
print("done:", o.out)
