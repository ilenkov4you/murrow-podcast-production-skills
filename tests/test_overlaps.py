# Offline check of skills/podcast-editing/scripts/overlaps.py on two synthetic tracks: no network, no Whisper.
#   python tests/test_overlaps.py [workdir]
# Host and Guest are tone "syllables" with pauses over a quiet noise floor. Guest comes in over Host for 2 s
# (an overlap), says a 0.4 s "uh-huh" in the middle of Host's phrase (a backchannel), and Host's voice leaks into
# Guest's track 30 dB down and 0.2 s late (Zoom's echo). A third overlap lies in a piece cut out of the episode.
# Expected: exactly the overlap and the backchannel, with episode time from timemap.json; the leak is not an overlap
# (with a wider --range it is the leak rule that keeps it out, and with --leak 0 it shows up). Exit code 0 on success.
# Needs numpy and ffmpeg (FFMPEG, ~/.local/whisper-env or PATH); without ffmpeg the wav files are read by the test.
import csv, importlib.util, json, os, shutil, subprocess, sys, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "podcast-editing", "scripts", "overlaps.py")
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="podcast-overlaps-")
os.makedirs(W, exist_ok=True)
SR, DUR = 16000, 26.0
rng = np.random.default_rng(7)


def voice(x, t0, t1, f0, amp=0.1, syl=0.18, gap=0.06):
    """Speech-like tone: syllables of harmonics of f0 with short pauses, from t0 to t1 seconds."""
    t = t0
    while t < t1 - 0.05:
        a, b = int(t * SR), int(min(t + syl, t1) * SR)
        n = np.arange(b - a) / SR
        s = sum(np.sin(2 * np.pi * f0 * k * n) / k for k in range(1, 6))
        env = np.minimum(1, np.minimum(n, n[-1] - n) / 0.01)  # 10 ms fades
        x[a:b] += (amp * s * env).astype(np.float32)
        f0 *= 1.03 if f0 < 200 else 0.95  # some intonation
        t += syl + gap
    return x


def track(noise_db):
    return (rng.standard_normal(int(DUR * SR)) * 10 ** (noise_db / 20)).astype(np.float32)


host, guest = track(-75), track(-85)
for t0, t1 in ((1.0, 7.0), (13.0, 18.0), (20.0, 24.0)):
    voice(host, t0, t1, 140)
host_voice = host.copy()
voice(guest, 5.0, 11.0, 220)              # overlap 5.0-7.0
voice(guest, 15.0, 15.4, 230, syl=0.4)    # backchannel 0.4 s
voice(guest, 21.0, 23.0, 220)             # overlap in a cut piece
d = int(0.2 * SR)                          # Host leaks into Guest's track: -30 dB, 0.2 s late
guest[d:] += host_voice[:-d] * 10 ** (-30 / 20)


def write_wav(p, x):
    with wave.open(p, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


A, B = os.path.join(W, "host.wav"), os.path.join(W, "guest.wav")
write_wav(A, host); write_wav(B, guest)
words = {"segments": [{"start": 4.8, "end": 7.2, "text": " hello there",
                       "words": [{"w": " hello", "s": 4.9, "e": 5.4}, {"w": " there", "s": 5.5, "e": 6.0}]}]}
json.dump(words, open(os.path.join(W, "words-final.json"), "w", encoding="utf-8"))
timemap = {"teaser": [], "keep": [[0.0, 19.5]], "main_offset_mp3": 10.0, "main_offset_video": 13.0}
json.dump(timemap, open(os.path.join(W, "timemap.json"), "w"))


def ffmpeg():
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return None


def run(out, *extra):
    args = ["--track", f"Host={A}", "--track", f"Guest={B}", "--words", os.path.join(W, "words-final.json"),
            "--timemap", os.path.join(W, "timemap.json"), "--out", out, *extra]
    if ffmpeg():
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], text=True, capture_output=True, encoding="utf-8")
        print(r.stdout, r.stderr)
        assert r.returncode == 0, "overlaps.py failed"
    else:  # no ffmpeg: read the wav files here
        spec = importlib.util.spec_from_file_location("overlaps", SCRIPT)
        ov = importlib.util.module_from_spec(spec); spec.loader.exec_module(ov)

        def frames_db(p):
            w = wave.open(p); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            n = int(SR * ov.H); m = len(x) // n
            return ov.band_db(x[:m * n].reshape(m, n))
        ov.frames_db = frames_db
        sys.argv = [SCRIPT, *args]
        ov.main()
    return list(csv.DictReader(open(out, encoding="utf-8"), delimiter="\t"))


failed = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        failed.append(name)


rows = run(os.path.join(W, "overlaps.tsv"))
src = lambda r: sum(float(v) * k for v, k in zip(r["source"].split(":"), (3600, 60, 1)))
check("exactly two places", len(rows) == 2, rows)
ov = [r for r in rows if r["kind"] == "overlap"]
bc = [r for r in rows if r["kind"] == "backchannel"]
check("one overlap at 5.0 s, about 2 s, Guest came in",
      len(ov) == 1 and abs(src(ov[0]) - 5.0) < 0.15 and abs(float(ov[0]["seconds"]) - 2.0) < 0.2
      and ov[0]["who"] == "Guest", ov)
check("one backchannel at 15.0 s, about 0.4 s, by Guest",
      len(bc) == 1 and abs(src(bc[0]) - 15.0) < 0.15 and abs(float(bc[0]["seconds"]) - 0.4) < 0.1
      and bc[0]["who"] == "Guest", bc)
check("episode time from timemap.json (mp3)", [r["episode"] for r in rows] == ["00:15", "00:25"],
      [r["episode"] for r in rows])
check("words around the overlap", ov and ov[0]["words"] == "hello there", ov and ov[0]["words"])
# A leak 30 dB down is also below the --range threshold; with a wider range only the leak rule keeps it out.
rows40 = run(os.path.join(W, "overlaps-range40.tsv"), "--range", "40")
check("with --range 40 the leak rule alone keeps the leak out", len(rows40) == 2, len(rows40))
rows0 = run(os.path.join(W, "overlaps-noleak.tsv"), "--range", "40", "--leak", "0")
check("with --range 40 and --leak 0 the leak shows up as an overlap from the start of Host's phrase (1-5 s)",
      any(src(r) < 4.5 for r in rows0), [r["source"] for r in rows0])
rows_cut = run(os.path.join(W, "overlaps-cut.tsv"), "--keep-cut")
check("--keep-cut lists the place cut out of the episode",
      len(rows_cut) == 3 and rows_cut[-1]["episode"] == "cut", [r["episode"] for r in rows_cut])
print("workdir:", W)
if failed:
    sys.exit(f"{len(failed)} failed: {', '.join(failed)}")
print("all ok")
