# Sound check before the build: measures background noise, hum and rumble, clipping, clicks, sibilance, low end and
# level spread of a recording and suggests the audio_pre line for edl.json - the ffmpeg chain build.py applies to
# speech before it sets loudness. The host listens to before/after and decides; the script changes no files but its own.
#   python audio_check.py <audio> [--start S --end S] [--edl edl.json] [--reference ref.mp3 [--ref-start S --ref-end S]]
#                         [--preview DIR --at SEC --len 30] [--chain "filters"] [--json out.json]
# <audio> - any file ffmpeg reads; usually out/edit-mp3.wav (after cuts, before processing) or the source recording.
# --start/--end - the seconds of <audio> to measure (default: all of it; 10-15 minutes are enough on a busy machine).
# --edl - edl.json of the episode: its audio_pre is "before" in the preview, and the filters this script does not
#   manage (a compressor, for example) stay at the end of the suggested line.
# --reference - a finished episode whose voice sound the host likes (--ref-start/--ref-end - the stretch to measure).
#   The average speech spectrum of the recording is brought to it in third-octave bands 80 Hz - 12.5 kHz with
#   firequalizer: the difference is smoothed over neighbouring bands, limited to +-6 dB, the level of 315 Hz - 4 kHz
#   is kept, bands above a codec low-pass of either file are left alone.
# --preview DIR --at SEC --len 30 - DIR/before.wav and DIR/after.wav from second SEC of <audio>, both brought to
#   -16 LUFS with the mp3 limiter of build.py, so the host compares them at one loudness.
# --chain - check and preview this chain instead of the suggestion (to try a softer or a stronger one).
# --json - all numbers, the suggestion and the checks in a file, for an agent.
# How it measures: ffmpeg decodes the file to 48 kHz mono and the script reads it in 10-second blocks (an hour takes
#   20-30 s and under 100 MB of memory on an M1).
#   20 ms windows: background - median level inside pauses (runs of 200 ms and longer 30 dB below speech, edges
#   trimmed; in a noisy recording without such runs - 3 dB above the 10th percentile), speech - 90th percentile of
#   window levels, clipping (3+ samples in a row at 98 % of full scale), clicks (the second difference has a peak
#   CREST times its RMS in a window), sibilance (5-9 kHz against 1-4 kHz in windows within 10 dB of speech), low end
#   (150-400 Hz share of speech energy), level spread (3-second blocks of speech).
#   0.5 s spectra with 2 Hz resolution: hum - narrow lines within 1 Hz of 50 or 60 Hz and their multiples, measured in
#   frames that are mostly pause (the voice masks them elsewhere); rumble - energy at 24-64 Hz against 100 Hz - 4 kHz
#   in speech; the average speech spectrum in third-octave bands.
# What it suggests (gentle; every filter with its reason): highpass=f=70 always; a second one if rumble is above
#   RUMBLE_NORM; bandreject on hum lines; adeclip if clipping is above CLIP_NORM; adeclick=t=4 if clicks are above
#   CLICK_NORM and a trial around them shows it removes them without touching speech; afftdn if the background at
#   -16 LUFS is above BG_AIM - the first setting of NR_STEPS that keeps speech (loud speech in every band 315 Hz - 4 kHz
#   and quiet speech within NR_SPEECH_DB, 5-9 kHz of vowels within VOWEL_HIGHS_DB, the background under them taken
#   out) and lowers pauses by NR_GAIN_MIN or more; firequalizer from --reference; deesser if sibilance is above SIB_NORM.
#   Trials run on four 20-second stretches with speech and pauses, one in each quarter of the measured range; the
#   final check prints background, speech, rumble, clicks and sibilance before and after and the time shift.
# afftdn delays the sound by 25 ms and firequalizer by its delay: the chain ends with atrim/apad that take the delay
#   back, so the sound stays in sync with the picture and is not shorter than before.
# adeclick takes about 2 minutes per hour of sound on an idle M1 (up to 7 under load), adeclip about as long, the
#   rest of the chain under 20 seconds. build.py applies audio_pre once per track (into out/clean-<track>.wav), so with
#   adeclick the sound of an hour-long episode builds 2-7 minutes longer.
# Room echo (reverberation) is not removed: no filter of this chain does that. A high-pass, a notch and a noise
#   reduction leave the echo as it is; a reference EQ only evens out the colour of the room.
# Exit code 0; 2 if a file can't be read.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, re, shutil, subprocess, threading
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


FF = ffmpeg_path()
SR = 48000
WIN = 960        # 20 ms
FRAME = 24000    # 0.5 s: 2 Hz resolution for hum
PER = FRAME // WIN
BLOCK = 20 * FRAME
FINE = 501       # fine spectrum kept: 0-1000 Hz
CENTERS = [1000 * 2 ** (k / 3) for k in range(-13, 13)]  # third-octave bands 50 Hz - 16 kHz
NOMINAL = [50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000,
           5000, 6300, 8000, 10000, 12500, 16000]
EDGES = [c * 2 ** (-1 / 6) for c in CENTERS] + [CENTERS[-1] * 2 ** (1 / 6)]
WBANDS = {"low": (150, 400), "mid": (1000, 4000), "sib": (5000, 9000), "full": (80, 12000)}
SPEECH_BANDS = [i for i, c in enumerate(NOMINAL) if 315 <= c <= 4000]  # where cleaning must not touch speech
EQ_BANDS = [i for i, c in enumerate(NOMINAL) if 80 <= c <= 12500]
BODY = [i for i, c in enumerate(NOMINAL) if 100 <= c <= 4000]

# Norms and limits. BG_NORM is an outside standard; RUMBLE_NORM, CLICK_NORM and SIB_NORM lie between two test Zoom
# episodes (rumble -21 and -47 dB, clicks 2.7 and 1.1 a minute, sibilance 3 and 11 dB) and need more recordings to be sure.
BG_NORM = -60      # background at the mp3 loudness (-16 LUFS), dBFS: the ACX room-tone limit for audiobooks
BG_AIM = -63       # what noise reduction aims for: 3 dB under the limit
# afftdn settings from strong to soft: (noise floor above the measured background, dB; reduction, dB). Stronger ones
# took more from speech than from noise on the test episodes: nf = background + 20 lost 0.6-0.7 dB of quiet speech and
# 2 dB of the highs of vowels, and nr above 10 added under 0.5 dB of quiet. The noise tracking mode (tn=1) removed
# only about 1 dB whatever nr and nf were.
# A noisy recording needs a lower floor: at 22 dB between speech and background nf = background + 10 took 6 dB of speech,
# nf = background - 5 took 0.4 dB. The first setting that passes the speech checks below is suggested.
NR_STEPS = [(15, 10), (10, 10), (10, 6), (5, 6), (0, 6), (-5, 6), (-10, 6)]
NR_GAIN_MIN = 1.0  # afftdn is suggested only if it lowers the pauses by at least this much over the filters before it
NR_SPEECH_DB = 0.5  # limit for loud speech in every band 315 Hz - 4 kHz and for quiet speech (word tails), dB
VOWEL_HIGHS_DB = 0.75  # limit for 5-9 kHz inside vowels: what a noise reduction takes there is the "air" of the voice
DECLICK = "adeclick=t=4"  # the default t=2 touched speech by 0.07-0.09 dB for one more click removed out of 17
HUM_DB = 8         # a narrow line at 50/60 Hz or a harmonic this much above its neighbours (2 Hz bins) is hum
RUMBLE_NORM = -30  # energy at 24-64 Hz against 100 Hz - 4 kHz in speech, dB; above - a second high-pass
CREST = 12         # click: the peak of the second difference is CREST times its RMS in a 20 ms window ...
CLICK_ABOVE = 25   # ... and this many dB above the median second-difference level of pauses
CLICK_NORM = 2     # clicks per minute; above - adeclick is tried
SIB_NORM = 6       # 95th percentile of (5-9 kHz minus 1-4 kHz) in loud windows, dB; above - deesser
CLIP_NORM = 1      # clipped runs per minute; above - adeclip
SPREAD_NORM = 10   # spread of speech level over 3 s blocks, dB; above - a note about a compressor
EQ_MAX = 6
MANAGED = {"highpass", "bandreject", "afftdn", "adeclick", "adeclip", "deesser", "firequalizer", "atrim", "asetpts", "apad"}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        sys.stderr.write("ffmpeg: " + r.stderr.decode("utf-8", "replace")[-2000:] + "\n"); sys.exit(2)
    return r


def decode(path, start=0.0, dur=None, chain=None):
    """A short stretch as float32 mono 48 kHz, optionally through a chain."""
    cmd = [FF, "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-vn", "-ac", "1", "-ar", str(SR)] + (["-af", chain] if chain else [])
    return np.frombuffer(run(cmd + ["-f", "f32le", "-"]).stdout, dtype=np.float32)


def db(x):
    return 10 * np.log10(np.maximum(x, 1e-20))


def sg(v, d=1):
    """Signed number or n/a (a trial without pauses, "s" or vowels has nothing to compare)."""
    return "n/a" if v is None else f"{v:+.{d}f}"


def pct(a, q):
    return float(np.percentile(a, q)) if len(a) else float("nan")


def bandpow(P, f, k):
    """Power spectra (rows) -> third-octave band powers in mean-square units."""
    idx = np.searchsorted(f, EDGES)
    return np.add.reduceat(P[:, :idx[-1]], idx[:-1], axis=1) * k


HW = np.hanning(WIN).astype(np.float32); KW = 2 / (WIN ** 2 * float(np.mean(HW ** 2)))
HF = np.hanning(FRAME).astype(np.float32); KF = 2 / (FRAME ** 2 * float(np.mean(HF ** 2)))
FW = np.fft.rfftfreq(WIN, 1 / SR); FFR = np.fft.rfftfreq(FRAME, 1 / SR)
WMASK = {n: (FW >= lo) & (FW < hi) for n, (lo, hi) in WBANDS.items()}


def windows(x):
    """20 ms windows and 0.5 s frames of a stretch (length a multiple of FRAME) -> dict of arrays."""
    w = x.reshape(-1, WIN)
    out = {"db": db((w.astype(np.float64) ** 2).mean(1))}
    d = np.diff(x, 2, prepend=x[:2]).reshape(-1, WIN)  # second difference: clicks up, voice down
    pk = np.abs(d).max(1); rms = np.sqrt((d.astype(np.float64) ** 2).mean(1)) + 1e-12
    out["crest"] = (pk / rms).astype(np.float32); out["dpk"] = db(pk ** 2).astype(np.float32); out["drms"] = db(rms ** 2).astype(np.float32)
    P = np.abs(np.fft.rfft(w * HW, axis=1)) ** 2
    for k, m in WMASK.items():
        out[k] = (P[:, m].sum(1) * KW).astype(np.float32)
    out["bands"] = bandpow(P, FW, KW).astype(np.float32)
    Pf = np.abs(np.fft.rfft(x.reshape(-1, FRAME) * HF, axis=1)) ** 2
    out["fbands"] = bandpow(Pf, FFR, KF).astype(np.float32)
    out["fine"] = (Pf[:, :FINE] * KF).astype(np.float32)
    return out


class Meter:
    """Collects windows() of blocks, counts clipped runs and the peak."""

    def __init__(self):
        self.parts, self.clips, self.peak, self.n = [], 0, 0.0, 0

    def feed(self, x):
        x = x[:len(x) // FRAME * FRAME]
        if not len(x):
            return
        self.n += len(x)
        self.parts.append(windows(x))
        a = np.abs(x)
        self.peak = max(self.peak, float(a.max()))
        hot = np.diff(np.r_[0, (a >= 0.98).astype(np.int8), 0])
        self.clips += int(((np.flatnonzero(hot == -1) - np.flatnonzero(hot == 1)) >= 3).sum())

    def done(self):
        self.w = {k: np.concatenate([p[k] for p in self.parts]) for k in self.parts[0]}
        del self.parts
        return self


def analyze(path, start=0.0, end=None, chain=None):
    """One streaming pass: ffmpeg -> 10 s blocks -> Meter; integrated loudness from ebur128 on the way."""
    cmd = [FF, "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if end:
        cmd += ["-t", f"{end - start:.3f}"]
    af = (chain + "," if chain else "") + "ebur128=framelog=quiet"
    cmd += ["-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-af", af, "-f", "f32le", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = []
    t = threading.Thread(target=lambda: err.append(p.stderr.read())); t.start()
    m, buf = Meter(), b""
    while True:
        chunk = p.stdout.read(BLOCK * 4)
        if not chunk:
            break
        buf += chunk
        k = len(buf) // (FRAME * 4) * FRAME * 4
        if k:
            m.feed(np.frombuffer(buf[:k], dtype=np.float32)); buf = buf[k:]
    p.wait(); t.join()
    log = err[0].decode("utf-8", "replace") if err else ""
    if p.returncode != 0 or not m.n:
        sys.stderr.write(f"can't read {path}:\n{log[-2000:]}\n"); sys.exit(2)
    mi = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    m.lufs = float(mi[-1]) if mi else None
    m.t0 = start
    return m.done()


def quiet_runs(lev, thr):
    """Windows inside pauses: runs of 10+ windows below thr, 3 windows trimmed at each edge."""
    q = (lev > -100) & (lev < thr)
    e = np.diff(np.r_[0, q.astype(np.int8), 0])
    inner = np.zeros(len(lev), bool)
    for a, b in zip(np.flatnonzero(e == 1), np.flatnonzero(e == -1)):
        if b - a >= 10:
            inner[a + 3:b - 3] = True
    return inner


def hum_lines(fine):
    """Narrow lines at 50 or 60 Hz and harmonics up to 1 kHz in an average 2 Hz spectrum."""
    best = []
    for f0 in (50, 60):
        lines = []
        for h in range(1, 20):
            k = int(round(h * f0 / 2))
            if k + 13 >= FINE:
                break
            nb = np.r_[fine[k - 12:k - 3], fine[k + 4:k + 13]]
            j = k - 1 + int(np.argmax(fine[k - 1:k + 2]))
            prom = float(db(fine[j]) - db(np.median(nb)))
            a, b, c = db(fine[j - 1:j + 2])
            off = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c < 0 else 0.0
            f = float((j + off) * 2)
            if prom >= HUM_DB and abs(f - h * f0) <= 1.0:  # mains hum sits on its multiple; a line 3 Hz off is not hum
                lines.append({"f": round(f, 1), "prominence_db": round(prom, 1)})
        if sum(l["prominence_db"] for l in lines) > sum(l["prominence_db"] for l in best):
            best = lines
    return best


def rumble_db(fine, fbands):
    """Energy at 24-64 Hz against 100 Hz - 4 kHz (sums over frames)."""
    return float(db(fine[:, 12:33].sum()) - db(fbands[:, BODY].sum()))


def measure(m):
    """Meter -> numbers (keys without _) and what the suggestion and the checks need (keys with _)."""
    W = m.w
    v = W["db"] > -100  # digital silence (pauses inserted by the build, fades) is not background
    speech = pct(W["db"][v], 90)
    qthr = speech - 30  # pauses: 30 dB below speech; a noisy recording has none - then 3 dB above its 10th percentile
    inner = quiet_runs(W["db"], qthr)
    if inner.sum() < 50:
        qthr = pct(W["db"][v], 10) + 3
        inner = quiet_runs(W["db"], qthr)
    bg = float(np.median(W["db"][inner])) if inner.sum() >= 50 else pct(W["db"][v], 5)
    sp = v & (W["db"] > max(bg + 15, speech - 20))
    loud = v & (W["db"] > speech - 10)
    nf = len(W["db"]) // PER
    fdb = W["db"][:nf * PER].reshape(nf, PER); fv = (fdb > -100).all(1)
    fsp = fv & ((fdb > max(bg + 15, speech - 20)).mean(1) >= 0.6)
    if fsp.sum() < 20:
        fsp = fv
    minutes = v.sum() * 0.02 / 60
    fq = inner[:nf * PER].reshape(nf, PER).mean(1)
    fhum = fv & (fq >= 0.5) if (fv & (fq >= 0.5)).sum() >= 10 else fv  # hum in pauses: the voice does not mask it there
    pause = inner if inner.any() else v & (W["db"] < pct(W["db"][v], 10))
    dfloor = float(np.median(W["drms"][pause]))
    cl = v & (W["crest"] >= CREST) & (W["dpk"] >= dfloor + CLICK_ABOVE)
    starts = np.flatnonzero(cl & ~np.r_[False, cl[:-1]])
    r = db(W["sib"][loud]) - db(W["mid"][loud])
    lv = []
    for i in range(len(W["db"]) // 150):
        s = sp[i * 150:(i + 1) * 150]
        if s.mean() >= 0.4:
            lv.append(float(db((10 ** (W["db"][i * 150:(i + 1) * 150][s] / 10)).mean())))
    lufs = m.lufs
    return {
        "minutes": round(minutes, 1), "loudness_lufs": lufs, "peak_dbfs": round(float(db(m.peak ** 2)), 1),
        "background_db": round(bg, 1), "speech_db": round(speech, 1), "snr_db": round(speech - bg, 1),
        "background_at_-16_lufs": round(bg - 16 - lufs, 1) if lufs is not None else None,
        "hum": hum_lines(W["fine"][fhum].mean(0)),
        "rumble_db": round(rumble_db(W["fine"][fsp], W["fbands"][fsp]), 1),
        "clipped_runs": m.clips, "clips_per_min": round(m.clips / max(minutes, 1e-9), 2),
        "clicks_per_min": round(len(starts) / max(minutes, 1e-9), 2),
        "sibilance_median_db": round(pct(r, 50), 1), "sibilance_p95_db": round(pct(r, 95), 1),
        "low_share_pct": round(100 * float(W["low"][sp].sum() / max(W["full"][sp].sum(), 1e-20)), 1),
        "speech_spread_db": round(pct(lv, 90) - pct(lv, 10), 1) if len(lv) > 10 else None,
        "speech_bands_db": [round(float(x), 2) for x in db(W["fbands"][fsp].mean(0))],
        "_t0": m.t0, "_speech": speech, "_qthr": qthr, "_dfloor": dfloor, "_fsp": fsp, "_fq": fq,
        "_clicks": (m.t0 + starts * 0.02).tolist(),
    }


# ---------- chains ----------
def split_chain(chain):
    """Split a filter chain on commas outside quotes."""
    out, cur, q = [], "", False
    for ch in chain or "":
        if ch == "'":
            q = not q
        if ch == "," and not q:
            out.append(cur); cur = ""
        else:
            cur += ch
    out.append(cur)
    return [f.strip() for f in out if f.strip()]


def with_latency(filters):
    """Filters -> chain string; atrim/apad at the end take back the delay of afftdn and firequalizer."""
    filters = [f for f in filters if f.split("=", 1)[0] not in ("atrim", "asetpts", "apad")]
    lat = pad = 0.0
    for f in filters:
        name = f.split("=", 1)[0]
        if name == "afftdn":
            lat += 0.025; pad += 0.025  # measured: 1200 samples at 48 kHz, 1102 at 44.1 kHz, the length is kept
        elif name == "firequalizer":
            mm = re.search(r"delay=([\d.]+)", f)
            lat += float(mm.group(1)) if mm else 0.01
    if lat:
        filters = filters + [f"atrim=start={lat:.3f}", "asetpts=N/SR/TB"] + ([f"apad=pad_dur={pad:.3f}"] if pad else [])
    return ",".join(filters)


# ---------- trials on stretches of the recording ----------
def stretches(M, n=4, length=20.0):
    """n stretches, one in each n-th part of the measured range: at least half speech, then the most pauses
    (the background is measured in pauses). -> start times in the file."""
    fsp, fq = M["_fsp"], M["_fq"]; per = int(length / 0.5)
    if len(fsp) <= per:
        return [M["_t0"]]
    ds = np.convolve(fsp.astype(float), np.ones(per), "valid")
    dq = np.convolve(fq.astype(float), np.ones(per), "valid")
    score = np.where(ds >= per / 2, dq, -1.0) + ds / (10 * per)
    parts = np.array_split(np.arange(len(ds)), n)
    return [M["_t0"] + float(p[int(np.argmax(score[p]))]) * 0.5 for p in parts if len(p)]


def lag_of(x, y):
    m = min(len(x), len(y), 4 * SR); a, b = np.diff(x[:m]), np.diff(y[:m]); N = 1 << (2 * m).bit_length()
    c = np.fft.irfft(np.fft.rfft(b, N) * np.conj(np.fft.rfft(a, N)), N); c = np.r_[c[-4800:], c[:4800]]
    return int(np.argmax(c)) - 4800


def trial(path, M, chain, starts, length=20.0, skip=2.0):
    """Chain on the stretches (2 s run-in for afftdn not counted) -> changes, before and after."""
    speech, dfloor = M["_speech"], M["_dfloor"]
    S = {"bg": [0.0, 0.0], "sp": [0.0, 0.0], "fine": [[], []], "fb": [[], []], "cl": [0, 0], "sib": [[], []], "lag": 0,
         "tail": [0.0, 0.0], "ss": [0.0, 0.0], "sv": [0.0, 0.0], "raw": [0.0, 0.0]}
    for s in starts:
        x = decode(path, max(0.0, s - skip), length + skip)
        y = decode(path, max(0.0, s - skip), length + skip, chain)
        k0 = int(min(skip, s) * SR)
        n = (min(len(x), len(y)) - k0) // FRAME * FRAME
        if n < FRAME:
            continue
        lag = lag_of(x[k0:], y[k0:])
        S["lag"] = lag if abs(lag) > abs(S["lag"]) else S["lag"]
        a, b = windows(x[k0:k0 + n]), windows(y[k0:k0 + n])
        inner = quiet_runs(a["db"], M["_qthr"]); loud = a["db"] > speech - 10
        bgw = float(np.median(a["db"][inner])) if inner.sum() >= 5 else speech - 45
        tail = (a["db"] > bgw + 15) & (a["db"] < speech - 15)  # quiet speech (word tails, soft syllables), noise <3 %
        ra = db(a["sib"]) - db(a["mid"])
        sibw, vow = loud & (ra > SIB_NORM), loud & (ra < -10)  # loud windows with an "s" and with a vowel
        for i, z in enumerate((a, b)):
            # quiet speech and the highs of vowels without the background under them (its level from the pauses of the
            # same stretch, before and after): removing noise is not a loss of speech
            nz = (z["bands"][inner][:, SPEECH_BANDS].sum(1).mean(), z["sib"][inner].mean()) if inner.sum() >= 5 else (0.0, 0.0)
            S["tail"][i] += float(z["bands"][tail][:, SPEECH_BANDS].sum() - tail.sum() * nz[0])
            S["sv"][i] += float(z["sib"][vow].sum() - vow.sum() * nz[1]); S["raw"][i] += float(z["sib"][vow].sum())
            S["ss"][i] += float(z["sib"][sibw].sum())
            S["bg"][i] += float((10 ** (z["db"][inner] / 10)).sum())
            S["sp"][i] = S["sp"][i] + z["bands"][loud].sum(0)
            S["fine"][i].append(z["fine"]); S["fb"][i].append(z["fbands"])
            S["cl"][i] += int(((z["crest"] >= CREST) & (z["dpk"] >= dfloor + CLICK_ABOVE)).sum())
            S["sib"][i].append(db(z["sib"][loud]) - db(z["mid"][loud]))
    ch = db(S["sp"][1]) - db(S["sp"][0])
    rb = [rumble_db(np.concatenate(S["fine"][i]), np.concatenate(S["fb"][i])) for i in (0, 1)]
    return {"background_change_db": round(float(db(S["bg"][1]) - db(S["bg"][0])), 1) if S["bg"][0] else None,
            "speech_band_change_db": [round(float(c), 2) for c in ch],
            "speech_worst_db": round(float(min(ch[i] for i in SPEECH_BANDS)), 2),
            "quiet_speech_change_db": round(float(db(S["tail"][1]) - db(S["tail"][0])), 2) if S["tail"][0] > 0 else None,
            "sibilant_highs_change_db": round(float(db(S["ss"][1]) - db(S["ss"][0])), 2) if S["ss"][0] else None,
            # judged only where the voice gives at least half of the 5-9 kHz energy of vowels
            "vowel_highs_change_db": round(float(db(S["sv"][1]) - db(S["sv"][0])), 2) if S["sv"][0] > 0.5 * S["raw"][0] > 0 else None,
            "rumble_db": [round(r, 1) for r in rb],
            "clicks": S["cl"], "sibilance_p95_db": [round(pct(np.concatenate(S["sib"][i]), 95), 1) for i in (0, 1)],
            "lag_samples": S["lag"], "seconds": round(len(starts) * length)}


# ---------- reference ----------
def reference_eq(M, R):
    """Speech spectrum of the recording -> the reference: gains per third-octave band 80 Hz - 12.5 kHz."""
    rec, ref = np.array(M["speech_bands_db"]), np.array(R["speech_bands_db"])
    d = ref - rec
    d -= np.mean(d[SPEECH_BANDS])  # the loudness is set later: the EQ keeps the level of 315 Hz - 4 kHz
    ok = np.ones(len(d), bool)
    for i in range(1, len(d)):  # a codec low-pass in either file (a fall of 12+ dB to the next band above 4 kHz)
        if NOMINAL[i] > 4000 and (rec[i] < rec[i - 1] - 12 or ref[i] < ref[i - 1] - 12):
            ok[i:] = False
            break
    idx = [i for i in EQ_BANDS if ok[i]]
    e = np.r_[d[idx[0]], d[idx], d[idx[-1]]]
    sm = 0.25 * e[:-2] + 0.5 * e[1:-1] + 0.25 * e[2:]
    g = np.clip(np.round(sm * 2) / 2, -EQ_MAX, EQ_MAX)
    return {NOMINAL[i]: float(x) for i, x in zip(idx, g)}, {NOMINAL[i]: round(float(d[i]), 1) for i in EQ_BANDS}


def eq_filter(gains):
    ent = ";".join(f"entry({f},{g:g})" for f, g in [(20, 0)] + sorted(gains.items()) + [(20000, 0)])
    # delay 0.03 s: within 0.7 dB of the target down to 100 Hz on white noise (0.01 s, the default, missed by 1.5 dB);
    # scale=loglog silently gave a flat response in ffmpeg 7.1
    return f"firequalizer=gain_entry='{ent}':delay=0.03"


# ---------- suggestion ----------
def harm(t):
    """The worst of the three speech checks of a trial against its limit, dB (below -NR_SPEECH_DB = too much)."""
    return min(t["speech_worst_db"], t["quiet_speech_change_db"] or 0,
               (t["vowel_highs_change_db"] or 0) * NR_SPEECH_DB / VOWEL_HIGHS_DB)


def suggest(path, M, eq=None, log=print):
    """-> [(filter, reason)]. Trials on the recording decide the noise reduction strength and whether adeclick helps."""
    out = [("highpass=f=70", "always: rumble below the voice (the build default)")]
    if M["rumble_db"] > RUMBLE_NORM:
        out.append(("highpass=f=70", f"rumble 24-64 Hz is {M['rumble_db']:.0f} dB against the voice (norm {RUMBLE_NORM} or lower): "
                    "knocks, pops, handling; a second high-pass makes the cut 24 dB per octave"))
    for h in M["hum"][:6]:
        out.append((f"bandreject=f={h['f']:g}:t=h:w=4", f"hum line at {h['f']:g} Hz, {h['prominence_db']:.0f} dB above its neighbours"))
    if M["clips_per_min"] > CLIP_NORM:
        out.append(("adeclip", f"{M['clips_per_min']:.1f} clipped runs a minute (norm {CLIP_NORM}); slow: several minutes "
                    "per hour of sound in every pass of the build"))
    if M["clicks_per_min"] > CLICK_NORM and M["_clicks"]:
        near = sorted(M["_clicks"])
        cst = [max(0.0, near[int(i)] - 10) for i in np.linspace(0, len(near) - 1, min(4, len(near)))]
        base = [f for f, _ in out]
        t0 = trial(path, M, with_latency(base), cst); t1 = trial(path, M, with_latency(base + [DECLICK]), cst)
        cb, ca = t0["clicks"][1], t1["clicks"][1]
        h = harm(t1) - harm(t0)
        log(f"  {DECLICK} around the clicks: clicks {cb} -> {ca}, speech {h:+.2f} dB")
        if cb and ca <= 0.7 * cb and h >= -0.2:
            out.append((DECLICK, f"{M['clicks_per_min']:.1f} clicks a minute (norm {CLICK_NORM}); on the trial {cb} -> {ca}, "
                        f"speech {h:+.1f} dB; slow: about 2 minutes per hour of sound in every pass of the build"))
        else:
            log(f"  {DECLICK} not suggested: it removed too few clicks or touched speech")
    bg16 = M["background_at_-16_lufs"]
    if bg16 is not None and bg16 > BG_AIM:
        steps = NR_STEPS if bg16 - BG_AIM > 3 else NR_STEPS[1:]  # a small excess starts from the softer setting
        base = [f for f, _ in out]
        st = stretches(M)
        b0 = trial(path, M, with_latency(base), st)["background_change_db"] or 0.0
        for off, nr in steps:
            f = f"afftdn=nr={nr}:nf={int(np.clip(round(M['background_db'] + off), -80, -20))}"
            t = trial(path, M, with_latency(base + [f]), st)
            log(f"  {f}: background {sg(t['background_change_db'], 1)} dB, loud speech {t['speech_worst_db']:+.2f}, "
                f"quiet speech {sg(t['quiet_speech_change_db'], 2)}, highs of vowels {sg(t['vowel_highs_change_db'], 2)} dB")
            if harm(t) >= -NR_SPEECH_DB:
                if (t["background_change_db"] or 0.0) > b0 - NR_GAIN_MIN:
                    log(f"  afftdn not suggested: the softest setting that spares speech lowers the pauses by less than {NR_GAIN_MIN:g} dB")
                    break
                out.append((f, f"background {M['background_db']:.0f} dBFS is {bg16:.0f} dBFS at -16 LUFS (limit {BG_NORM}); "
                            f"with the filters above it: pauses {sg(t['background_change_db'], 1)} dB ({sg(b0, 1)} without afftdn), speech "
                            f"{t['speech_worst_db']:+.1f}, quiet speech {sg(t['quiet_speech_change_db'], 1)}, "
                            f"highs of vowels {sg(t['vowel_highs_change_db'], 1)} dB"))
                break
        else:
            log("  afftdn not suggested: even the softest setting touched speech")
    if eq:
        out.append((eq_filter(eq), "tone of the reference: " + ", ".join(f"{f} Hz {g:+g}" for f, g in eq.items() if g)))
    shift = (np.mean([g for f, g in (eq or {}).items() if 5000 <= f <= 8000] or [0])
             - np.mean([g for f, g in (eq or {}).items() if 1000 <= f <= 4000] or [0]))
    sib = M["sibilance_p95_db"] + shift  # the reference EQ makes "s" brighter or softer
    if sib > SIB_NORM:
        i = 0.5 if sib > SIB_NORM + 6 else 0.4
        out.append((f"deesser=i={i:g}", f"sibilance {sib:+.0f} dB (5-9 kHz against 1-4 kHz in loud windows"
                    f"{', after the EQ' if shift else ''}; norm {SIB_NORM}); i=0.4 lowered the highs of an \"s\" by 2 dB "
                    "and left vowels alone on the test episodes"))
    return out


def preview(path, at, length, before, after, d):
    """before.wav and after.wav at -16 LUFS with the mp3 limiter of build.py (3 s run-in not included)."""
    os.makedirs(d, exist_ok=True)
    pre = min(3.0, at)
    for name, ch in (("before", before), ("after", after)):
        body = f"{ch + ',' if ch else ''}atrim=start={pre:.3f},asetpts=N/SR/TB"
        base = [FF, "-nostdin", "-hide_banner", "-ss", f"{at - pre:.3f}", "-t", f"{length + pre:.3f}", "-i", path, "-vn", "-ac", "1", "-ar", str(SR)]
        r = run(base + ["-af", body + ",loudnorm=print_format=json", "-f", "null", "-"])
        txt = r.stderr.decode("utf-8", "replace")
        gain = -16 - float(json.loads(txt[txt.rindex("{"):txt.rindex("}") + 1])["input_i"])
        dst = os.path.join(d, f"{name}.wav")
        run(base + ["-af", f"{body},volume={gain:.2f}dB,alimiter=limit=0.794:attack=5:release=60:level=false",
                    "-c:a", "pcm_s16le", "-y", dst])
        print(f"{name}: {dst} ({ch or 'no processing'})")


def main():
    a = argparse.ArgumentParser(description="Sound check before the build and a suggested audio_pre for edl.json.")
    a.add_argument("audio"); a.add_argument("--start", type=float, default=0.0); a.add_argument("--end", type=float)
    a.add_argument("--edl"); a.add_argument("--reference"); a.add_argument("--chain")
    a.add_argument("--ref-start", type=float, default=0.0); a.add_argument("--ref-end", type=float)
    a.add_argument("--preview"); a.add_argument("--at", type=float, default=0.0); a.add_argument("--len", type=float, default=30.0)
    a.add_argument("--json")
    o = a.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    cur = "highpass=f=70"
    if o.edl:
        cur = json.load(open(o.edl, encoding="utf-8")).get("audio_pre", cur)
    keep = [f for f in split_chain(cur) if f.split("=", 1)[0] not in MANAGED]
    M = measure(analyze(o.audio, o.start, o.end))
    p = lambda k, v, note="": print(f"  {k:<44}{v}{('   ' + note) if note else ''}")
    print(f"{o.audio}: {M['minutes']} min measured, loudness {M['loudness_lufs']} LUFS, peak {M['peak_dbfs']} dBFS")
    p("background (pauses)", f"{M['background_db']} dBFS", f"{M['background_at_-16_lufs']} dBFS at -16 LUFS; limit {BG_NORM}")
    p("speech (90th percentile of 20 ms windows)", f"{M['speech_db']} dBFS", f"signal to noise {M['snr_db']} dB")
    p("hum lines 50/60 Hz", ", ".join(f"{h['f']} Hz +{h['prominence_db']} dB" for h in M["hum"]) or "none", f"line = {HUM_DB}+ dB above its neighbours")
    p("rumble 24-64 Hz against the voice", f"{M['rumble_db']} dB", f"norm {RUMBLE_NORM} or lower")
    p("clipping (3+ samples at full scale)", f"{M['clipped_runs']} runs, {M['clips_per_min']} a minute", f"norm {CLIP_NORM}")
    p("clicks", f"{M['clicks_per_min']} a minute", f"norm {CLICK_NORM}")
    p("sibilance 5-9 kHz against 1-4 kHz", f"{M['sibilance_p95_db']} dB (95th pct), median {M['sibilance_median_db']}", f"norm {SIB_NORM}")
    p("low end 150-400 Hz share of speech", f"{M['low_share_pct']} %", "compare with a reference")
    sp = M["speech_spread_db"]
    p("speech level spread (3 s blocks)", f"{sp} dB", f"above {SPREAD_NORM}: keep a compressor in audio_pre" if sp and sp > SPREAD_NORM else "")
    eq = R = None
    if o.reference:
        R = measure(analyze(o.reference, o.ref_start, o.ref_end))
        eq, diff = reference_eq(M, R)
        print(f"reference {o.reference}: {R['minutes']} min")
        print("  band, Hz        " + " ".join(f"{f:>6}" for f in diff))
        print("  ref - recording " + " ".join(f"{v:>+6.1f}" for v in diff.values()))
        print("  EQ gain         " + " ".join(f"{eq.get(f, 0):>+6.1f}" for f in diff))
    print("checks on the recording:")
    rec = suggest(o.audio, M, eq)
    chain = with_latency([f for f, _ in rec] + keep)
    print("suggested audio_pre:")
    print("  " + json.dumps(chain))
    for f, why in rec:
        print(f"  - {f.split(':')[0] if f.startswith('firequalizer') else f}: {why}")
    for f in keep:
        print(f"  - {f}: kept from the current audio_pre")
    if any(f.startswith(("afftdn", "firequalizer")) for f, _ in rec):
        print("  - atrim/asetpts/apad: take back the delay of afftdn (25 ms) and firequalizer (its delay)")
    print("  room echo is not removed by any of these filters")
    test = o.chain or chain
    managed = [f for f in split_chain(test) if f.split("=", 1)[0] in MANAGED]  # a kept compressor is not part of the check
    clean = with_latency([f for f in managed if not f.startswith("firequalizer")])
    t = trial(o.audio, M, clean, stretches(M))
    print(f"check of {'--chain' if o.chain else 'the suggestion'} (its filters of this script, without the EQ) on {t['seconds']} s of speech: "
          f"background {sg(t['background_change_db'], 1)} dB, speech 315 Hz - 4 kHz worst band {t['speech_worst_db']:+.2f} dB, "
          f"quiet speech {sg(t['quiet_speech_change_db'], 2)} dB, highs of vowels {sg(t['vowel_highs_change_db'], 2)} dB, "
          f"highs of \"s\" {sg(t['sibilant_highs_change_db'], 2)} dB, "
          f"rumble {t['rumble_db'][0]} -> {t['rumble_db'][1]} dB, clicks {t['clicks'][0]} -> {t['clicks'][1]}, "
          f"sibilance {t['sibilance_p95_db'][0]} -> {t['sibilance_p95_db'][1]} dB, time shift {t['lag_samples']} samples")
    te = None
    if eq:
        te = trial(o.audio, M, with_latency(managed), stretches(M))
        print("  speech change with the EQ (band: target / measured, dB): " + ", ".join(
            f"{NOMINAL[i]}: {eq.get(NOMINAL[i], 0):+.1f}/{te['speech_band_change_db'][i]:+.1f}" for i in EQ_BANDS))
    if o.preview:
        preview(o.audio, o.at, o.len, cur, test, o.preview)
    if o.json:
        res = {k: v for k, v in M.items() if not k.startswith("_")}
        res.update({"audio_pre": chain, "filters": [{"filter": f, "why": w} for f, w in rec], "check": t, "check_with_eq": te,
                    "reference": {k: v for k, v in R.items() if not k.startswith("_")} if R else None, "eq": eq})
        json.dump(res, open(o.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
