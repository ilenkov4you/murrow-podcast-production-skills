# Lost speech in a Whisper transcript with word timestamps: pauses between words longer than --min-gap seconds
# with sound louder than --loud-db dB for more than --min-loud seconds. Whisper with word timestamps tends to drop
# speech after long pauses (whole sentences of 8-28 seconds), and loud sound inside a "pause" is the sign of lost words.
#   python gaps.py words.json interview-16k.wav <offset> [--words-offset N]
# Inputs: words.json - output of trw.py (or words-final.json); interview-16k.wav - the audio that was transcribed;
#   offset - the source second where the wav starts; --words-offset - what to add to word times to get source time
#   (0 for words-final.json, which is already in source time; by default equal to offset, as for trw.py output).
# Output: one line per suspicious place (source time, pause length, how much of it is loud, words around it)
#   and, as the last line, a ready regap.py command to re-transcribe those places.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, wave
import numpy as np

a = argparse.ArgumentParser()
a.add_argument("words"); a.add_argument("audio"); a.add_argument("offset", type=float)
a.add_argument("--words-offset", type=float, default=None)
a.add_argument("--min-gap", type=float, default=1.2)
a.add_argument("--loud-db", type=float, default=-35)
a.add_argument("--min-loud", type=float, default=0.4)
o = a.parse_args()
woff = o.offset if o.words_offset is None else o.words_offset
W = json.load(open(o.words))
A = wave.open(o.audio); SR = A.getframerate()
X = np.frombuffer(A.readframes(A.getnframes()), dtype=np.int16).astype(np.float32) / 32768
H = int(SR * 0.02); n = len(X) // H
E = 20 * np.log10(np.sqrt((X[:n * H].reshape(n, -1) ** 2).mean(1)) + 1e-9)  # dB per 20 ms window
words = [(w["s"] + woff, w["e"] + woff, w["w"]) for s in W["segments"] for w in s["words"]]
end = o.offset + n * 0.02
pts = [(o.offset, o.offset, "<start>")] + words + [(end, end, "<end>")]
found = []
for (s1, e1, w1), (s2, e2, w2) in zip(pts, pts[1:]):
    g = s2 - e1
    if g <= o.min_gap:
        continue
    seg = E[max(0, int((e1 - o.offset) / 0.02)):int((s2 - o.offset) / 0.02)]
    loud = (seg > o.loud_db).sum() * 0.02
    if loud > o.min_loud:
        found.append((e1, s2))
        print(f"{e1:8.2f}-{s2:8.2f} pause {g:5.1f} s, loud {loud:4.1f} s ({loud / g:4.0%}) | ...{w1.strip()} / {w2.strip()}...")
print(f"places: {len(found)}")
if found:
    print("regap.py transcribe", o.audio, f"{o.offset:g}", "regap.json", " ".join(f"{x:.2f}-{y:.2f}" for x, y in found),
          "--words", o.words, f"--words-offset {woff:g}", '--prompt "<the same prompt as for trw.py>"')
