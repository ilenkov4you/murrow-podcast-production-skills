# Cut plan -> list of kept pieces for build.py.
#   python plan.py plan.json
# plan.json: words (json with words, source time; for reference), audio (16 kHz mono wav) + audio_offset (the source
#   time where that wav starts), start, end (source time), edl (the edl.json to write into; it must exist),
#   cuts: [{from, to, why}] - from = start of the first word to cut, to = start of the first word to keep,
#   pause_min (seconds; longer silences get shortened), pause_keep (how much silence to keep on each side), quiet_db.
# Each boundary is moved to the quietest 20 ms window nearby. Writes "keep" into the edl file and cuts.tsv next to plan.json.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, os, sys, wave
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


def refine(t, lo, hi):
    a, b = max(0, t2i(t + lo)), min(n, t2i(t + hi))
    if b <= a:
        return t
    return round(i2t(a + int(np.argmin(E[a:b]))) + HOP / 2, 3)


q = float(P.get("quiet_db", -42))
print(f"noise floor (10th percentile) {np.percentile(E, 10):.1f} dB, speech (median) {np.median(E):.1f} dB, silence threshold {q} dB")

start = refine(P["start"], -0.3, 0.0)
end = refine(P["end"], 0.0, 0.6)
cuts = []
for c in P["cuts"]:
    a = refine(c["from"], -0.25, 0.02)
    b = refine(c["to"], -0.25, 0.0)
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
