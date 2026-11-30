# Transcribes one audio file with local Whisper (mlx, Apple Silicon) and writes the segments to JSON.
#   python tr.py <audio> <out.json> [--lang en] [--prompt "names and terms"]
# --lang: Whisper language code (en, ru, de, ...). Default: the WHISPER_LANG environment variable, otherwise
#   Whisper detects the language itself. The language is saved in the output ("language"); check.py uses it.
# --prompt: names and terms Whisper should spell right, e.g. "Podcast. Jane Example, Acme Books, The Paper Garden."
# Progress is printed to stderr (tqdm); run.sh writes it to the job log.
import sys, json, argparse, os
import mlx_whisper
a = argparse.ArgumentParser()
a.add_argument("src"); a.add_argument("out")
a.add_argument("--lang", default=os.environ.get("WHISPER_LANG") or None)
a.add_argument("--prompt", default="")
a.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
o = a.parse_args()
r = mlx_whisper.transcribe(o.src, path_or_hf_repo=o.model, language=o.lang,
                           initial_prompt=o.prompt or None, verbose=False)
tmp = o.out + ".tmp"
json.dump({"language": r.get("language", o.lang),
           "segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in r["segments"]]},
          open(tmp, "w"), ensure_ascii=False)
os.replace(tmp, o.out)
print("done:", o.out)
