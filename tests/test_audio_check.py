# Offline test of skills/podcast-editing/scripts/audio_check.py on synthetic sound: no network, no Whisper.
#   python tests/test_audio_check.py [workdir]
# "Speech" is a tone with gliding pitch and 50 harmonics (up to ~9 kHz) in syllables with pauses between phrases.
#   noisy - plus hum at 50 and 150 Hz and white noise: hum lines and noise must be found, and the suggested audio_pre
#           must have bandreject at 50 Hz and afftdn;
#   clean - the same speech with a faint background: no bandreject and no afftdn in the suggestion;
#   reference - the clean speech against a copy tilted by +3 dB per octave: the EQ must lift the highs and cut the lows.
# Needs ffmpeg (FFMPEG, ~/.local/whisper-env or PATH); without it the test says so and exits 0. Exit code 1 on a failure.
import json, os, shutil, subprocess, sys, tempfile, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "podcast-editing", "scripts", "audio_check.py")
SR = 48000
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="audio-check-test-")
os.makedirs(W, exist_ok=True)
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")
ff = [p for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
                  os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")) if p and os.path.exists(p)]
if not ff:
    print("SKIP: no ffmpeg (FFMPEG, ~/.local/whisper-env or PATH)")
    sys.exit(0)


def speech(sec=60, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(int(sec * SR)) / SR
    f0 = 140 * (1 + 0.15 * np.sin(2 * np.pi * 0.7 * t) + 0.05 * np.sin(2 * np.pi * 2.3 * t))  # pitch glides like a voice
    ph = 2 * np.pi * np.cumsum(f0) / SR
    x = sum(np.sin(k * ph + rng.uniform(0, 6.3)) / k for k in range(1, 51)) * 0.08
    syl = 0.55 + 0.45 * np.sin(2 * np.pi * 4 * t)            # syllables
    phrase = ((t % 1.7) < 1.2).astype(float)                   # 1.2 s phrases, 0.5 s pauses
    k = int(0.02 * SR)
    phrase = np.convolve(phrase, np.ones(k) / k, "same")      # soft edges
    return (x * syl * phrase).astype(np.float64), rng


def tilt(x, db_per_octave):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= (np.maximum(f, 50) / 1000) ** (db_per_octave / 6.02)
    return np.fft.irfft(X, len(x))


def write(name, x):
    p = os.path.join(W, name)
    w = wave.open(p, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    return p


failed = []


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what, flush=True)
    if not ok:
        failed.append(what)


def run(*args):
    out = os.path.join(W, os.path.basename(args[0]) + ".json")
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args, "--json", out], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
        check(False, f"audio_check.py {os.path.basename(args[0])} -> exit {r.returncode}")
        return None
    return json.load(open(out, encoding="utf-8"))


s, rng = speech()
t = np.arange(len(s)) / SR
noise = rng.standard_normal(len(s))
noisy = write("noisy.wav", s + 0.006 * np.sin(2 * np.pi * 50 * t) + 0.003 * np.sin(2 * np.pi * 150 * t) + 0.003 * noise)
clean_x = s + 0.0001 * noise
clean = write("clean.wav", clean_x)
ref = write("reference.wav", tilt(clean_x, 3) * 0.7)

J = run(noisy)
if J:
    hz = [h["f"] for h in J["hum"]]
    check(any(abs(f - 50) < 1.5 for f in hz) and any(abs(f - 150) < 1.5 for f in hz), f"noisy: hum lines found at 50 and 150 Hz ({hz})")
    check(J["background_at_-16_lufs"] > -63, f"noisy: background above the aim ({J['background_at_-16_lufs']} dBFS at -16 LUFS)")
    check("bandreject=f=50" in J["audio_pre"] or "bandreject=f=49" in J["audio_pre"], "noisy: bandreject at 50 Hz suggested")
    check("afftdn" in J["audio_pre"], f"noisy: afftdn suggested ({J['audio_pre']})")
    check(J["check"]["lag_samples"] == 0, f"noisy: the suggested chain keeps sync (shift {J['check']['lag_samples']} samples)")
J = run(clean)
if J:
    check("afftdn" not in J["audio_pre"] and "bandreject" not in J["audio_pre"], f"clean: no afftdn and no bandreject ({J['audio_pre']})")
J = run(clean, "--reference", ref)
if J:
    eq = {int(k): v for k, v in (J["eq"] or {}).items()}
    check(eq.get(8000, 0) >= 2 and eq.get(125, 0) <= -2, f"reference: highs up and lows down (125 Hz {eq.get(125)}, 8 kHz {eq.get(8000)})")
    check(max(abs(v) for v in eq.values()) <= 6, "reference: gains within +-6 dB")
    check("firequalizer" in J["audio_pre"] and "atrim=start=0.030" in J["audio_pre"], "reference: firequalizer with its delay taken back")
print(f"FAILED: {'; '.join(failed)} (files in {W})" if failed else "all passed")
if not failed and len(sys.argv) < 2:
    shutil.rmtree(W, ignore_errors=True)  # 17 MB of wav files in a temporary folder
sys.exit(1 if failed else 0)
