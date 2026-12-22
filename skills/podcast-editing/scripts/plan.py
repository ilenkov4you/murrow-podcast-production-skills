# Cut plan -> list of kept pieces for build.py.
#   python plan.py plan.json
# plan.json: words (json with words, source time, e.g. words-final.json; keeps the boundaries out of the words next to a cut), audio (16 kHz mono wav) + audio_offset (the source
#   time where that wav starts), start, end (source time), edl (the edl.json to write into; it must exist),
#   cuts: [{from, to, why}] - from = start of the first word to cut, to = start of the first word to keep,
#   pause_min (seconds; longer silences get shortened), pause_keep (how much silence to keep on each side), quiet_db.
# Each boundary is moved to the quietest 20 ms window nearby. The start of a cut goes no deeper than KEPT_SLACK into the
#   kept word before it: the quietest point within 0.25 s is often the closure of a "t" or "k" inside that word. The end
#   of a cut goes back up to CUT_SLACK into the last word cut (Whisper often puts the start of the next word too late),
#   but not past the middle of the cut, so a short cut does not disappear. The limits were set on 48 joins of one
#   edited interview and checked on 29 of another. Without words in plan.json the kept word is not protected (a warning).
#   Writes "keep" into the edl file and cuts.tsv next to plan.json.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import bisect, json, os, sys, wave
import numpy as np

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit("usage: python plan.py plan.json  (format: see the header of this script)")
P = json.load(open(sys.argv[1]))
BASE = os.path.dirname(os.path.abspath(sys.argv[1]))
A = wave.open(os.path.expanduser(P["audio"]))
SR = A.getframerate()
X = np.frombuffer(A.readframes(A.getnframes()), dtype=np.int16).astype(np.float32) / 32768
OFF = P["audio_offset"]
HOP = 0.02
n = len(X) // int(SR * HOP)
E = 20 * np.log10(np.sqrt((X[:n * int(SR * HOP)].reshape(n, -1) ** 2).mean(1)) + 1e-9)  # dB per 20 ms window
t2i = lambda t: int(round((t - OFF) / HOP))
i2t = lambda i: OFF + i * HOP


KEPT_SLACK, CUT_SLACK = 0.05, 0.2  # seconds a boundary may go into the word before it: a kept word, a cut word


def load_words(p):
    p = os.path.expanduser(p)
    p = p if os.path.exists(p) else os.path.join(BASE, p)  # like audio: from the current directory, else next to plan.json
    return sorted((w["s"], w["e"]) for s in json.load(open(p, encoding="utf-8"))["segments"] for w in s.get("words", []))


WORDS = []
if P.get("words"):
    try:
        WORDS = load_words(P["words"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"warning: could not read words ({e})")
if not WORDS:
    print("warning: no words in plan.json - a boundary may land inside the word before it")
STARTS = [w[0] for w in WORDS]


def after_word(t, lo, slack=KEPT_SLACK):
    """How far back from t the search may go: to the end of the word before t, less slack."""
    i = bisect.bisect_left(STARTS, t - 0.01) - 1  # the last word that starts before t; t itself is a word start
    return lo if i < 0 else max(lo, min(WORDS[i][1], t) - t - slack)


def before_word(t, hi):
    """How far forward from t the search may go: to the start of the next word."""
    i = bisect.bisect_left(STARTS, t - 0.01)
    return hi if i >= len(STARTS) else min(hi, max(STARTS[i] - t, 0.0) + 0.02)


def refine(t, lo, hi):
    a, b = max(0, t2i(t + lo)), min(n, t2i(t + hi))
    if b <= a:
        return t
    return round(i2t(a + int(np.argmin(E[a:b]))) + HOP / 2, 3)


q = float(P.get("quiet_db", -42))
print(f"noise floor (10th percentile) {np.percentile(E, 10):.1f} dB, speech (median) {np.median(E):.1f} dB, silence threshold {q} dB")

start = refine(P["start"], after_word(P["start"], -0.3), 0.0)
end = refine(P["end"], 0.0, before_word(P["end"], 0.6))
cuts = []
for c in P["cuts"]:
    half = max((c["to"] - c["from"]) / 2, HOP)
    a = refine(c["from"], after_word(c["from"], -0.25), min(0.06, half))
    b = refine(c["to"], max(after_word(c["to"], -0.25, CUT_SLACK), -half), 0.0)
    cuts.append((a, b, c["why"], "cut"))

# pauses: quiet stretches longer than pause_min inside the kept part
pm, pk = float(P.get("pause_min", 1.6)), float(P.get("pause_keep", 0.35))
quiet = E < q
i = t2i(start)
while i < t2i(end):
    if quiet[i]:
        j = i
        while j < n and quiet[j]:
            j += 1
        a, b = i2t(i), i2t(j)
        if b - a >= pm and not any(ca - 0.1 <= a <= cb + 0.1 or ca - 0.1 <= b <= cb + 0.1 for ca, cb, _, _ in cuts):
            cuts.append((round(a + pk, 3), round(b - pk, 3), f"pause {b-a:.1f} s -> {2*pk:.1f} s", "pause"))
        i = j
    else:
        i += 1
cuts.sort()
keep, cur = [], start
for a, b, why, kind in cuts:
    if a > cur:
        keep.append([round(cur, 3), round(a, 3)])
    cur = max(cur, b)
keep.append([round(cur, 3), end])
keep = [k for k in keep if k[1] - k[0] > 0.05]
total = sum(b - a for a, b in keep)
hms = lambda t: f"{int(t)//3600}:{int(t)%3600//60:02d}:{t%60:05.2f}"
print(f"start {hms(start)}, end {hms(end)}, was {hms(end-start)}, kept {hms(total)}, "
      f"cuts {sum(1 for c in cuts if c[3]=='cut')}, pauses shortened {sum(1 for c in cuts if c[3]=='pause')} "
      f"(-{sum(b-a for a,b,_,k in cuts if k=='pause'):.0f} s)")
with open(os.path.join(BASE, "cuts.tsv"), "w") as f:
    f.write("from\tto\tseconds\tkind\twhy\n")
    for a, b, why, kind in cuts:
        f.write(f"{hms(a)}\t{hms(b)}\t{b-a:.1f}\t{kind}\t{why}\n")
edl_path = os.path.join(BASE, P["edl"])
edl = json.load(open(edl_path))
edl["keep"] = keep
json.dump(edl, open(edl_path, "w"), ensure_ascii=False, indent=1)
print("keep ->", edl_path, len(keep), "pieces")
