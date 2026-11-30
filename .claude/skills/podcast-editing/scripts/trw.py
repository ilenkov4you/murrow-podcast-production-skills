# Transcribe one file with mlx-whisper and word timestamps (word_timestamps) - for cuts and subtitles.
#   python trw.py <audio> <out.json> [--lang en] [--prompt "names, titles"]
# --lang: Whisper language code (en, ru, de, ...). Default: the WHISPER_LANG environment variable, otherwise
#   Whisper detects the language itself. The detected or given language is saved in the output ("language"),
#   and regap.py reuses it.
# Output: {"language": ..., "segments": [{start, end, text, words: [{w, s, e, p}]}]}, time from the start of <audio>.
import sys, json, argparse, os
import mlx_whisper
a = argparse.ArgumentParser()
a.add_argument("src"); a.add_argument("out")
a.add_argument("--lang", default=os.environ.get("WHISPER_LANG") or None)
a.add_argument("--prompt", default="")
a.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
o = a.parse_args()
r = mlx_whisper.transcribe(o.src, path_or_hf_repo=o.model, language=o.lang,
                           initial_prompt=o.prompt or None, verbose=False, word_timestamps=True)
segs = []
for s in r["segments"]:
    segs.append({"start": s["start"], "end": s["end"], "text": s["text"],
                 "words": [{"w": w["word"], "s": w["start"], "e": w["end"], "p": round(w.get("probability", 0), 3)} for w in s.get("words", [])]})
tmp = o.out + ".tmp"
json.dump({"language": r.get("language", o.lang), "segments": segs}, open(tmp, "w"), ensure_ascii=False)
os.replace(tmp, o.out)
print("done:", o.out)
