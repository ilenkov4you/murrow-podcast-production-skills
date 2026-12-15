# Transcribe one file with Whisper and word timestamps (word_timestamps) - for cuts and subtitles.
# mlx-whisper on a Mac with Apple Silicon, faster-whisper on Linux, Windows and Intel Macs (whisper_backend.py).
#   python trw.py <audio> <out.json> [--lang en] [--prompt "names, titles"] [--model small]
# --lang: Whisper language code (en, ru, de, ...). Default: the WHISPER_LANG environment variable, otherwise
#   Whisper detects the language itself. The detected or given language is saved in the output ("language"),
#   and regap.py reuses it.
# --model: large-v3-turbo by default (or the WHISPER_MODEL environment variable); small or medium on a slow CPU.
# Output: {"language": ..., "segments": [{start, end, text, words: [{w, s, e, p}]}]}, time from the start of <audio>.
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
r = Whisper(o.model).transcribe(o.src, language=o.lang, prompt=o.prompt, words=True, progress=True)
segs = []
for s in r["segments"]:
    segs.append({"start": s["start"], "end": s["end"], "text": s["text"],
                 "words": [{"w": w["word"], "s": w["start"], "e": w["end"], "p": round(w["probability"] or 0, 3)} for w in s["words"]]})
tmp = o.out + ".tmp"
json.dump({"language": r["language"], "segments": segs}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
os.replace(tmp, o.out)
print("done:", o.out)
