# Offline check of skills/podcast-editing/scripts/build.py on edge cases of the cut list: no network, no Whisper.
#   python tests/test_build_edges.py [workdir]
# The source is a 200 Hz tone over quiet noise, so any hard edge in the joined sound shows as a jump between samples.
# Cases: teaser pieces out of source order (a full cross-fade, no click), the conversation from the first second of
# the file, no pause after the teaser, a recording whose pauses a noise gate zeroed (the room sound is silence),
# and compare_with naming a file that is not there (a warning, the build goes on). Each builds the mp3 sound only and
# checks that edit-mp3.wav is exactly as long as timemap.json says. Exit code 0 on success.
# Needs numpy and ffmpeg (FFMPEG, ~/.local/whisper-env or PATH).
import json, os, shutil, subprocess, sys, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "skills", "podcast-editing", "scripts", "build.py")
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="podcast-build-edges-")
os.makedirs(W, exist_ok=True)
SR = 48000
failed = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f" - {detail}"), flush=True)
    if not ok:
        failed.append(name)


def write_wav(p, y):
    w = wave.open(p, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()


def read_wav(p):
    w = wave.open(p)
    y = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    w.close()
    return y


def tone(sec, seed=1):
    t = np.arange(int(sec * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 200 * t) + 0.003 * np.random.default_rng(seed).standard_normal(len(t))).astype(np.float32)


def build(name, src, edl):
    d = os.path.join(W, name)
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    write_wav(os.path.join(d, "src.wav"), src)
    e = {"src": os.path.join(d, "src.wav"), "name": "ep", "out_dir": "out", "card_sec": 1.0, "mp3_gap_sec": 1.0,
         "teaser": [], "keep": []}
    e.update(edl)
    json.dump(e, open(os.path.join(d, "edl.json"), "w"))
    r = subprocess.run([sys.executable, "-I", BUILD, os.path.join(d, "edl.json"), "--only", "audio", "--track", "mp3"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    check(f"{name}: build exits 0", ok, (r.stdout + r.stderr)[-800:])
    if not ok:
        return None, r
    y = read_wav(os.path.join(d, "out", "edit-mp3.wav"))
    T = json.load(open(os.path.join(d, "out", "timemap.json")))
    check(f"{name}: edit-mp3.wav as long as timemap.json", abs(len(y) / SR - T["mp3_len"]) < 0.001,
          f"{len(y) / SR:.4f} s against {T['mp3_len']}")
    return y, r


NATURAL = 2 * np.pi * 200 / SR * 0.3 + 0.02  # the largest step of the tone itself, plus the noise

y, _ = build("teaser out of order", tone(14), {"teaser": [[6.0, 7.0], [2.0, 3.5]], "keep": [[8.0, 12.0]]})
if y is not None:
    j = np.abs(np.diff(y[SR - 2000:SR + 2000])).max()  # the join of the two teaser pieces is at 1.0 s
    check("teaser out of order: no click at the join", j < NATURAL, f"step {j:.3f}")

build("conversation from the first second", tone(8), {"keep": [[0.0, 3.0], [4.0, 6.0]]})
build("no pause after the teaser", tone(8), {"keep": [[1.0, 3.0], [4.0, 6.0]], "mp3_gap_sec": 0})
build("no pause, no cross-fades", tone(8), {"keep": [[1.0, 3.0], [4.0, 6.0]], "mp3_gap_sec": 0, "room_tone": False,
                                             "xfade_ms": 0})

# Speech-like: the level rises and falls three times a second, so no quiet stretch of 0.2 s exists outside the pauses,
# and a noise gate wrote exact zeros in the pauses.
gated = tone(12) * (0.2 + np.abs(np.sin(2 * np.pi * 3 * np.arange(12 * SR) / SR))).astype(np.float32)
for a, b in ((3.0, 4.0), (7.0, 8.0)):
    gated[int(a * SR):int(b * SR)] = 0
y, _ = build("pauses zeroed by a noise gate", gated, {"teaser": [[8.5, 10.0]], "keep": [[0.5, 3.0], [4.0, 7.0]]})
if y is not None:
    gap = y[int(1.6 * SR):int(2.4 * SR)]  # inside the 1 s pause after the 1.5 s teaser
    check("pauses zeroed by a noise gate: the pause after the teaser is silent", np.abs(gap).max() < 1e-3,
          f"peak {np.abs(gap).max():.4f}")

_, r = build("compare_with not found", tone(8), {"keep": [[1.0, 6.0]], "compare_with": os.path.join(W, "nope.mp3")})
check("compare_with not found: a warning", "not found" in r.stdout, r.stdout[-400:])

if failed:
    sys.exit("FAILED: " + "; ".join(failed))
print("all build.py edge checks passed")
