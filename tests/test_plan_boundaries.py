# Offline check of the cut boundaries of skills/podcast-editing/scripts/plan.py: no network, no Whisper, no ffmpeg.
#   python tests/test_plan_boundaries.py [workdir]
# The sound is made of noise "words". The word before each cut has a dip inside it (the closure of a "t" or "k") that is
# quieter than the join between the words, so a search for the quietest point alone cuts the word in half.
# Cases: words without a pause, a pause between the words, the last word before "end" with speech right after it, a word
# timestamp that runs past the cut, a cut without speech before it, and a plan without words (old behaviour, a warning).
import json, os, subprocess, sys, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(ROOT, "skills", "podcast-editing", "scripts", "plan.py")
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="podcast-plan-")
os.makedirs(W, exist_ok=True)
SR, SLACK = 16000, 0.05
failed = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f" - {detail}"), flush=True)
    if not ok:
        failed.append(name)


def level(x, a, b, db):
    n = np.random.default_rng(int(a * 1000)).standard_normal(int(b * SR) - int(a * SR))
    x[int(a * SR):int(b * SR)] = 10 ** (db / 20) * n


x = np.zeros(int(14 * SR), np.float32)
level(x, 0, 14, -70)
WORDS = [("one", 1.0, 1.5), ("two", 1.5, 2.0), ("slip", 2.0, 2.5), ("three", 2.5, 3.0),       # no pauses at all
         ("four", 5.0, 5.5), ("slip", 5.9, 6.4), ("five", 6.8, 7.3),                         # pauses of 0.4 s
         ("last", 9.0, 9.5), ("chat", 9.7, 10.5)]                                            # talk right after the end
for _, a, b in WORDS:
    level(x, a, b, -20)
    level(x, b - 0.16, b - 0.10, -60)   # the closure inside the word
for t in (1.5, 2.0, 2.5):
    level(x, t - 0.01, t + 0.01, -35)   # the join between words is louder than the closure
w = wave.open(os.path.join(W, "a.wav"), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()


def run(name, cuts, words=WORDS, **extra):
    p = {"audio": os.path.join(W, "a.wav"), "audio_offset": 0, "start": 1.0, "end": 9.5, "edl": "edl.json",
         "pause_min": 9, "cuts": [{"from": a, "to": b, "why": "test"} for a, b in cuts]}
    if words is not None:
        json.dump({"segments": [{"words": [{"w": t, "s": a, "e": b} for t, a, b in words]}]}, open(os.path.join(W, "words.json"), "w"))
        p["words"] = "words.json"
    p.update(extra)
    json.dump(p, open(os.path.join(W, "plan.json"), "w")); json.dump({}, open(os.path.join(W, "edl.json"), "w"))
    r = subprocess.run([sys.executable, "-I", PLAN, os.path.join(W, "plan.json")], capture_output=True, text=True, encoding="utf-8")
    check(f"{name}: exits 0", r.returncode == 0, r.stderr[-600:])
    return json.load(open(os.path.join(W, "edl.json"))).get("keep", []), r.stdout


k, _ = run("no pauses", [(2.0, 2.5)])
check("no pauses: the word before the cut is whole", len(k) == 2 and 2.0 - SLACK <= k[0][1] <= 2.07, k)
check("no pauses: the next word is whole, the cut has not shrunk below half", len(k) == 2 and 2.24 <= k[1][0] <= 2.51, k)
check("end: stops before the speech that follows", 9.5 <= k[-1][1] <= 9.72, k)
k, _ = run("pauses", [(5.9, 6.8)])
check("pauses: the boundary is in the pause", len(k) == 2 and 5.5 - SLACK <= k[0][1] <= 5.92 and 6.4 - SLACK <= k[1][0] <= 6.8, k)
k, _ = run("timestamp past the cut", [(2.0, 2.5)], [(t, a, b + 0.3 if t == "two" else b) for t, a, b in WORDS])
check("timestamp past the cut: the boundary stays at the cut", len(k) == 2 and 2.0 - SLACK <= k[0][1] <= 2.07, k)
SHORT = [("one", 1.0, 1.5), ("two", 1.5, 2.34), ("uh", 2.34, 2.5), ("three", 2.5, 3.0)]
k, _ = run("a cut of 0.16 s", [(2.34, 2.5)], SHORT)
check("a cut of 0.16 s: does not disappear", len(k) == 2 and k[1][0] - k[0][1] >= 0.03, k)
k, _ = run("cut in silence", [(4.0, 4.6)])
check("cut in silence: within 0.25 s", len(k) == 2 and 3.74 <= k[0][1] <= 4.03 and 4.34 <= k[1][0] <= 4.61, k)
k, out = run("no words", [(5.9, 6.8)], None)
check("no words: works as before, with a warning", len(k) == 2 and "words" in out.lower() and "warning" in out.lower(), out)
if failed:
    sys.exit("FAILED: " + "; ".join(failed))
print("all plan.py boundary checks passed")
