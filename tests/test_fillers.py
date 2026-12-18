# Offline check of skills/podcast-editing/scripts/fillers.py: no network, no Whisper, only numpy.
# A synthetic 16 kHz wav with "words" (voiced tones with a changing pitch), a hesitation "uh" (a steady tone with
# harmonics) in one pause, a breath (noise) in another, and a words.json with a repeat ("это это"), a filler word
# Whisper wrote ("э"), a broken-off word ("пр- проект"), a hyphenated word Whisper split ("чуть -чуть", not a repeat)
# and "да, да" (a repeat with a low score).
#   python tests/test_fillers.py [workdir]
# Exit code 0 if every check passes.
import json, os, subprocess, sys, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "podcast-editing", "scripts", "fillers.py")
for stream in (sys.stdout, sys.stderr):  # the script prints Cyrillic; a Windows pipe is cp1252
    stream.reconfigure(encoding="utf-8", errors="replace")
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="podcast-fillers-")
os.makedirs(W, exist_ok=True)
SR = 16000
rng = np.random.default_rng(7)
failed = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f" - {detail}"), flush=True)
    if not ok:
        failed.append(name)


def tone(dur, f0, db, glide=0.0, vibrato=0.0):
    """A voiced sound: harmonics 1-12 with falling amplitude, smooth 30 ms edges."""
    t = np.arange(int(dur * SR)) / SR
    f = f0 * (1 + glide * t / dur) * (1 + vibrato * np.sin(2 * np.pi * 5 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = sum(np.sin(k * ph) / k for k in range(1, 13))
    env = np.minimum(1, np.minimum(t, dur - t) / 0.03)
    return (x / np.abs(x).max() * env * 10 ** (db / 20)).astype(np.float32)


def word(dur, db=-18):
    """A "word": a voiced tone with a gliding pitch and a burst of noise (a consonant) in the middle."""
    x = tone(dur, 140, db, glide=0.4)
    m = len(x) // 2
    x[m - 800:m + 800] = rng.normal(0, 10 ** (db / 20) * 0.5, 1600)
    return x


total = 9.0
x = rng.normal(0, 10 ** (-62 / 20), int(total * SR)).astype(np.float32)  # room noise, about -62 dB
put = lambda t, y: x.__setitem__(slice(int(t * SR), int(t * SR) + len(y)), x[int(t * SR):int(t * SR) + len(y)] + y)
WORDS = [("Ну", 1.0, 1.5), ("вот", 2.4, 2.9),        # pause 1.5-2.4 with "uh" at 1.75-2.15
         ("это", 3.8, 4.2), ("это", 4.3, 4.7),       # pause 2.9-3.8 with a breath at 3.15-3.55; then a repeat
         ("э", 4.8, 5.1), ("дом", 5.2, 5.6),         # a filler word Whisper wrote
         ("пр-", 5.7, 5.85), ("проект", 5.95, 6.5),  # a broken-off word
         ("чуть", 6.6, 6.85), ("-чуть,", 6.85, 7.1),  # a hyphenated word split by Whisper: not a repeat
         ("да,", 7.3, 7.5), ("да.", 7.6, 7.8), ("Всё.", 8.0, 8.4)]
for w, s, e in WORDS:
    put(s, word(e - s))
put(1.75, tone(0.4, 118, -24, vibrato=0.01))  # "uh": steady pitch and timbre
b = rng.normal(0, 1, int(0.4 * SR)).astype(np.float32)
b = np.convolve(b, np.ones(4) / 4, "same")  # a breath: noise, a little darker than white
put(3.15, b / np.abs(b).max() * 10 ** (-26 / 20) * np.hanning(len(b)).astype(np.float32))

wav = os.path.join(W, "synthetic-16k.wav")
with wave.open(wav, "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
    f.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
words = os.path.join(W, "words.json")
json.dump({"language": "ru", "segments": [{"start": 1.0, "end": 8.4, "text": " ".join(w for w, _, _ in WORDS),
                                           "words": [{"w": " " + w, "s": s, "e": e, "p": 0.9} for w, s, e in WORDS]}]},
          open(words, "w", encoding="utf-8"), ensure_ascii=False)
cuts = os.path.join(W, "cuts.json")
r = subprocess.run([sys.executable, "-I", SCRIPT, words, wav, "0", "--json", cuts, "--min-score", "0"],
                   capture_output=True, text=True, encoding="utf-8")
print(r.stdout)
check("fillers.py exits with 0", r.returncode == 0, r.stderr[-1500:])
C = json.load(open(cuts, encoding="utf-8")) if os.path.exists(cuts) else []
kind = lambda k: [c for c in C if c["kind"] == k]

s = kind("sound")
check("the voiced 'uh' in the pause is found", any(1.65 <= c["from"] <= 1.85 and c["to"] <= 2.4 for c in s), s)
check("the breath (noise) is not taken for a sound", not any(2.9 < c["from"] < 3.8 for c in s), s)
check("only one sound", len(s) == 1, s)
check("its score is high", all(c["score"] >= 0.5 for c in s), s)
rep = kind("repeat")
check("the repeat 'это это' is found, the first one cut", any(c["from"] == 3.8 and c["to"] == 4.3 and c["score"] >= 0.5 for c in rep), rep)
check("'чуть -чуть' is not a repeat", not any(6.5 < c["from"] < 7.0 for c in rep), rep)
check("'да, да' is a repeat with a low score", any(c["from"] == 7.3 and c["score"] < 0.5 for c in rep), rep)
fl = kind("filler")
check("the filler word 'э' is found", any(c["from"] == 4.8 and c["to"] == 5.2 for c in fl), fl)
br = kind("broken")
check("the broken-off word 'пр-' is found", any(c["from"] == 5.7 and c["to"] == 5.95 and c["score"] >= 0.9 for c in br), br)
check("every cut has from < to and a reason", all(c["from"] < c["to"] and c["why"] for c in C), C)

r = subprocess.run([sys.executable, "-I", SCRIPT, words, wav, "0", "--json", cuts], capture_output=True, text=True, encoding="utf-8")
C2 = json.load(open(cuts, encoding="utf-8")) if os.path.exists(cuts) else []
check("the default --min-score leaves out 'да, да'", r.returncode == 0 and not any(c["from"] == 7.3 for c in C2), C2)

print(f"{len(failed)} failed" if failed else "all fillers.py checks passed")
sys.exit(1 if failed else 0)
