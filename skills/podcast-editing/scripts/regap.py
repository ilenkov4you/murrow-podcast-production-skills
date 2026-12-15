# Re-transcription of lost speech and patches to Whisper words. Two steps:
#
# 1. transcribe - re-transcribe every place from gaps.py separately, with --pad seconds of margin on each side
#    (the model is loaded once for all places). For each place prints the words of the first and the second pass
#    side by side, and the second-pass words that start inside the pause itself - candidates for lost words; writes
#    regap.json: [{from, to, words: [{w, s, e, p}]}], source time. A candidate is not yet a lost word: the second pass
#    shifts timing, and a familiar word from the edge of the pause lands inside it (in practice most candidates
#    are such shifts, and only a few are real losses).
#      python regap.py transcribe interview-16k.wav <offset> regap.json 4684.98-4686.58 ... \
#          --words words.json [--words-offset <offset>] --prompt "names, titles" [--lang en]
#    Use the same prompt as for trw.py: without it the second pass may not hear the same names and phrases.
#    --lang: default is the WHISPER_LANG environment variable, then the "language" saved in --words by trw.py,
#    otherwise Whisper detects it (unreliable on short pieces, so pass it if you can).
#    Toward the end of a piece, second-pass word times can be off by half a second or more, so choose the patch
#    window by the words, not by the whole piece.
#
# 2. patch - words-final.json: first-pass words in source time, where in every window --take a-b the first-pass words
#    are replaced with second-pass words from regap.json (from the piece the window falls into).
#    End the window before a word that both passes have: a window that reaches the shifted copy of such a word
#    in the second pass doubles it.
#    The raw words.json is not changed. Without --take, only converts times to source time.
#      python regap.py patch words.json regap.json words-final.json --words-offset <offset> --take 4683.85-4685.8
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, os, sys

sys.stdout.reconfigure(line_buffering=True)  # progress per place goes to the log immediately, not when the buffer fills

a = argparse.ArgumentParser()
sub = a.add_subparsers(dest="cmd", required=True)
t = sub.add_parser("transcribe")
t.add_argument("audio"); t.add_argument("offset", type=float); t.add_argument("out"); t.add_argument("ranges", nargs="+")
t.add_argument("--words"); t.add_argument("--words-offset", type=float, default=None)
t.add_argument("--pad", type=float, default=2.0)
t.add_argument("--prompt", default="")
t.add_argument("--lang", default=os.environ.get("WHISPER_LANG") or None)
t.add_argument("--model", default=None)  # large-v3-turbo, or the WHISPER_MODEL environment variable
p = sub.add_parser("patch")
p.add_argument("words"); p.add_argument("regap"); p.add_argument("out")
p.add_argument("--words-offset", type=float, default=0.0)
p.add_argument("--take", action="append", default=[])
o = a.parse_args()
rng = lambda x: tuple(map(float, x.split("-")))

if o.cmd == "transcribe":
    import wave
    import numpy as np
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from whisper_backend import Whisper
    W = Whisper(o.model)
    A = wave.open(o.audio); SR = A.getframerate()
    X = np.frombuffer(A.readframes(A.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    first, lang = [], o.lang
    if o.words:
        WJ = json.load(open(o.words))
        lang = lang or WJ.get("language")
        woff = o.offset if o.words_offset is None else o.words_offset
        first = [(w["s"] + woff, w["w"]) for s in WJ["segments"] for w in s["words"]]
    res = []
    for r in o.ranges:
        a0, b0 = rng(r); a0 -= o.pad; b0 += o.pad
        y = X[max(0, int((a0 - o.offset) * SR)):int((b0 - o.offset) * SR)]
        out = W.transcribe(y, language=lang, prompt=o.prompt, words=True)
        ws = [{"w": w["word"], "s": round(a0 + w["start"], 3), "e": round(a0 + w["end"], 3), "p": round(w["probability"] or 0, 3)}
              for s in out["segments"] for w in s.get("words", [])]
        res.append({"from": round(a0, 3), "to": round(b0, 3), "words": ws})
        old = [w for s, w in first if a0 <= s < b0]
        ga, gb = rng(r)  # the pause itself: second-pass words that start inside it are candidates for lost words
        inside = [w["w"] for w in ws if ga + 0.1 <= w["s"] < gb - 0.1]
        print(f"{a0:.2f}-{b0:.2f}: " + (f"WORDS IN PAUSE {ga:.2f}-{gb:.2f}: {''.join(inside).strip()}" if inside else "no words in pause"))
        if first:
            print("  before: " + "".join(old).strip())
        print("   after: " + " ".join(f"{w['s']:.2f}{w['w']}" for w in ws))
    json.dump(res, open(o.out, "w"), ensure_ascii=False, indent=1)
    print("->", o.out)
else:
    W = json.load(open(o.words)); R = json.load(open(o.regap))
    for s in W["segments"]:
        s["start"] = round(s["start"] + o.words_offset, 3); s["end"] = round(s["end"] + o.words_offset, 3)
        for w in s["words"]:
            w["s"] = round(w["s"] + o.words_offset, 3); w["e"] = round(w["e"] + o.words_offset, 3)
    notes = []
    for tk in o.take:
        a0, b0 = rng(tk)
        src = [c for c in R if c["from"] <= a0 and b0 <= c["to"]]
        if not src:
            sys.exit(f"window {tk} does not fall entirely into any piece of regap.json")
        new = [w for w in src[0]["words"] if a0 <= w["s"] < b0]
        hit = [s for s in W["segments"] if any(a0 <= w["s"] < b0 for w in s["words"])]
        if not hit:  # no first-pass words in the window - insert into the segment that starts before the window
            hit = [max((s for s in W["segments"] if s["start"] <= a0), key=lambda s: s["start"])]
        for k, s in enumerate(hit):
            keep = [w for w in s["words"] if not (a0 <= w["s"] < b0)]
            s["words"] = sorted(keep + (new if k == 0 else []), key=lambda w: w["s"])
            s["text"] = "".join(w["w"] for w in s["words"])
        notes.append(f"{tk}: " + "".join(w["w"] for w in new).strip())
        print(f"{tk}: inserted {len(new)} words:", "".join(w["w"] for w in new).strip())
    W["patches"] = notes
    json.dump(W, open(o.out, "w"), ensure_ascii=False)
    print("->", o.out, f"(source time, patches {len(notes)})")
