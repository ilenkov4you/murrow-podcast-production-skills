# Places where both people talk at once, from Zoom's separate audio tracks ("Record a separate audio file for each
# participant"). On the shared track such a place cannot be cut apart: the words of both are mixed, and a key moment of
# an argument turns into a mess. An editor working by hand moves overlapping replies apart in time on separate tracks;
# this script only lists the places for "What to check" in editing.md. It changes no sound.
#   $PY overlaps.py --track Host=source/a.m4a --track Guest=source/b.m4a [--words words-final.json]
#       [--timemap out/timemap.json] [--timeline mp3|video] [--min 0.4] [--out overlaps.tsv]
# Track time is source time, as in words-final.json; both tracks start together (Zoom writes them the same length).
# How it works:
#   1. Each track is decoded to 16 kHz mono in blocks and measured in 20 ms frames: dB of the speech band 200-4000 Hz;
#      the sound is not kept. Full-band loudness takes low rumble for speech: on a real episode the host's track
#      carried rumble below 200 Hz, 30 dB above its speech band, while the guest spoke.
#      Of 31 places where Whisper on the separate tracks heard only one person, full-band loudness listed 15 as
#      overlaps, the speech band 3.
#   2. Speech on a track: a frame louder than the track's own floor by --above dB (floor - 10th percentile of frames
#      that are not digital silence: Zoom writes exact zeros while a participant is quiet) and not more than --range dB
#      below the track's loud speech (99th percentile). Each track gets its own thresholds, so a quiet microphone and
#      a loud one are judged alike.
#   3. Leakage: without headphones, Zoom's echo can leave the other person's voice in a track, tens of dB quieter and
#      up to half a second late (the round trip). A frame is not speech if it is more than --leak dB quieter than the
#      other track's loudest frame over the last 0.5 s, both levels counted from each track's loud speech; a leak 30 dB
#      down does not pass. The price: on a real episode without echo the rule took the quietest fifth of the speech
#      frames inside confirmed overlaps (ends of syllables), and 2 short ones of 18 fell under --min; --leak 30 keeps
#      them when everyone wore headphones.
#   4. Gaps up to 0.25 s inside speech are filled, sounds shorter than 0.1 s are dropped; an overlap is a stretch where
#      both tracks have speech, at least --min seconds long.
#   5. Kinds. "backchannel": one of the two says less than --short seconds around the overlap (a phrase is speech with
#      pauses up to 0.5 s) - "uh-huh", "yeah", a laugh; usually fine to leave. "overlap": both talk longer - on the
#      shared track the words of both are mixed; listen, and if the meaning is lost, take the place from the separate
#      tracks or cut one of the replies.
# Output (tab-separated, by source time): source time, episode time (by timemap.json; "teaser" if the place is also
#   in the teaser, "partly cut" if a cut takes part of it), seconds, kind, who (backchannel - who said the short reply;
#   overlap - who came in over the other), words of the shared transcript around the place (words-final.json).
#   Places that are entirely cut out of the episode are not listed (their number is printed); --keep-cut lists them
#   with "cut" for episode time. Prints the number of places of each kind and the 10 longest overlaps.
# An hour of recording: under a minute per track on an M1 (decoding), under 50 MB of memory.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, shutil, subprocess
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


H = 0.02            # frame, s
SR = 16000
SILENT = -100.0     # dB: below this a frame is digital silence (Zoom gates a quiet participant to exact zeros)
FILL, DROP = 0.25, 0.1   # gaps filled inside speech, shortest sound kept, s
PHRASE = 0.5        # pauses inside one phrase, s (for the length of a reply around an overlap)
ECHO = 0.5          # how late the other person's voice can come back in a track, s
BAND = (200, 4000)  # speech band, Hz: rumble below it is not speech


def band_db(x):
    """dB of the speech band (BAND Hz) in each row of x (20 ms frames at 16 kHz), on the scale of plain RMS."""
    n = x.shape[1]
    w = np.hanning(n).astype(np.float32)
    f = np.fft.rfftfreq(n, 1 / SR)
    P = np.abs(np.fft.rfft(x * w, axis=1)[:, (f >= BAND[0]) & (f <= BAND[1])]) ** 2
    return (10 * np.log10(2 * P.sum(axis=1) / (n * n * np.mean(w * w)) + 1e-12)).astype(np.float32)


def frames_db(src):
    """Speech-band dB per 20 ms frame of a file, decoded by ffmpeg to 16 kHz mono in blocks (an hour is
    180,000 numbers)."""
    n = int(SR * H)
    p = subprocess.Popen([ffmpeg_path(), "-v", "error", "-i", src, "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], stdout=subprocess.PIPE)
    out, rest = [], b""
    while True:
        b = p.stdout.read(2 * n * 3000)  # 60 s
        if not b:
            break
        b = rest + b
        m = len(b) // (2 * n)
        rest = b[2 * n * m:]
        out.append(band_db(np.frombuffer(b[:2 * n * m], dtype=np.int16).astype(np.float32).reshape(m, n) / 32768))
    if p.wait() != 0:
        sys.exit(f"ffmpeg could not read {src}")
    return np.concatenate(out) if out else np.zeros(0, np.float32)


def runs(mask):
    """[(first frame, frame after the last)] of True stretches."""
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def fill(mask, gap):
    out, g, r = mask.copy(), int(round(gap / H)), runs(mask)
    for (_, b), (c, _) in zip(r, r[1:]):
        if c - b <= g:
            out[b:c] = True
    return out


def drop(mask, shortest):
    out, k = mask.copy(), int(round(shortest / H))
    for a, b in runs(mask):
        if b - a < k:
            out[a:b] = False
    return out


def recent_max(x, back, ahead=0.06):
    """For every frame - the largest value of x over [t - back, t + ahead]."""
    b, f = int(round(back / H)), int(round(ahead / H))
    p = np.concatenate([np.full(b, -200, np.float32), x, np.full(f, -200, np.float32)])
    out = p[:len(x)].copy()
    for k in range(1, b + f + 1):
        np.maximum(out, p[k:k + len(x)], out=out)
    return out


def speech(lv, o):
    """Speech masks of two tracks and the numbers behind them."""
    info, rel, raw = [], [], []
    for x in lv:
        ns = x[x > SILENT]
        if len(ns) < 100:
            sys.exit("a track is almost all digital silence - is it the right file?")
        floor, loud = float(np.percentile(ns, 10)), float(np.percentile(ns, 99))
        thr = max(floor + o.above, loud - o.range)
        info.append(dict(floor=floor, loud=loud, thr=thr))
        rel.append(x - loud)
        raw.append(x > thr)
    masks = []
    for i in (0, 1):
        m = raw[i]
        if o.leak > 0:
            leak = rel[i] < recent_max(rel[1 - i], ECHO) - o.leak
            info[i]["leak_frames"] = int(np.sum(m & leak))
            m = m & ~leak
        masks.append(drop(fill(m, FILL), DROP))
    return masks, info


def span(mask, a, b):
    """The phrase of a track around frames a..b: speech with pauses up to PHRASE, as (start, end) in frames."""
    s, e = a, b
    while s > 0 and mask[s - 1]:
        s -= 1
    while e < len(mask) and mask[e]:
        e += 1
    return s, e


def hms(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def mmss(t):
    t = int(max(0.0, t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def place(tm, timeline, s, e):
    """Episode time of the kept part of [s, e], a note ('teaser', 'partly cut') and the kept seconds."""
    if not tm:
        return "", "", e - s
    off = tm["main_offset_mp3"] if timeline == "mp3" else tm["main_offset_video"]
    first, kept = None, 0.0
    for a, b in tm["keep"]:
        lo, hi = max(s, a), min(e, b)
        if hi > lo:
            if first is None:
                first = off + lo - a
            kept += hi - lo
        off += b - a
    notes = []
    toff = 0.0
    for a, b in tm.get("teaser", []):
        if min(e, b) > max(s, a):
            notes.append("teaser " + mmss(toff + max(s, a) - a))
        toff += b - a
    if first is not None and kept < (e - s) - 0.05:
        notes.append("partly cut")
    return ("cut" if first is None else mmss(first)), ", ".join(notes), kept


def main():
    a = argparse.ArgumentParser(description="Places where both people talk at once, from Zoom's separate tracks.")
    a.add_argument("--track", action="append", required=True, help="Name=file, twice")
    a.add_argument("--words", help="words-final.json (source time) - words around each place")
    a.add_argument("--timemap", help="out/timemap.json - episode time; places cut out of the episode are skipped")
    a.add_argument("--timeline", choices=["mp3", "video"], default="mp3",
                   help="which file the episode time follows (default mp3)")
    a.add_argument("--min", type=float, default=0.4, help="shortest overlap to list, s (default 0.4)")
    a.add_argument("--short", type=float, default=1.0,
                   help="a reply shorter than this around an overlap is a backchannel, s (default 1.0)")
    a.add_argument("--above", type=float, default=20.0, help="speech: dB above the track's floor (default 20)")
    a.add_argument("--range", type=float, default=30.0,
                   help="speech: at most this many dB below the track's loud speech (default 30)")
    a.add_argument("--leak", type=float, default=20.0,
                   help="not speech if this many dB quieter than the other track (default 20; 0 - off)")
    a.add_argument("--keep-cut", action="store_true", help="also list places cut out of the episode")
    a.add_argument("--out", default="overlaps.tsv")
    o = a.parse_args()
    if len(o.track) != 2:
        sys.exit("exactly two tracks are needed: --track Name=file twice")
    names, files = zip(*(t.split("=", 1) for t in o.track))
    lv = []
    for nm, f in zip(names, files):
        lv.append(frames_db(f))
        print(f"{nm}: {len(lv[-1]) * H / 60:.1f} min, digital silence {np.mean(lv[-1] <= SILENT):.0%}", flush=True)
    n = min(map(len, lv))
    if abs(len(lv[0]) - len(lv[1])) * H > 1:
        print(f"warning: the tracks differ in length by {abs(len(lv[0]) - len(lv[1])) * H:.1f} s - "
              "they may not start together; using the shorter one")
    lv = [x[:n] for x in lv]
    masks, info = speech(lv, o)
    for nm, q, m in zip(names, info, masks):
        print(f"{nm}: floor {q['floor']:.1f} dB, loud speech {q['loud']:.1f} dB, speech above {q['thr']:.1f} dB, "
              f"speech {np.sum(m) * H / 60:.1f} min, frames dropped as the other's voice {q.get('leak_frames', 0)}")
    phr = [fill(m, PHRASE) for m in masks]
    tm = json.load(open(o.timemap, encoding="utf-8")) if o.timemap else None
    words = []
    if o.words:
        W = json.load(open(o.words, encoding="utf-8"))
        words = [(w["s"], w["e"], w["w"]) for s in W["segments"] for w in s["words"]]

    rows, cut = [], 0
    for fa, fb in runs(masks[0] & masks[1]):
        s, e = fa * H, fb * H
        if e - s < o.min - 1e-6:
            continue
        sp = [span(phr[i], fa, fb) for i in (0, 1)]
        ln = [(q[1] - q[0]) * H for q in sp]
        if min(ln) < o.short:
            kind, who = "backchannel", names[int(np.argmin(ln))]
        else:
            kind, who = "overlap", names[0] if sp[0][0] > sp[1][0] else names[1]
        ep, note, kept = place(tm, o.timeline, s, e)
        if ep == "cut":
            cut += 1
            if not o.keep_cut:
                continue
        txt = "".join(w for ws, we, w in words if we > s - 0.5 and ws < e + 0.5).strip()
        rows.append(dict(s=s, e=e, sec=e - s, kind=kind, who=who, ep=ep, note=note, txt=txt, ln=ln))

    with open(o.out, "w", encoding="utf-8") as f:
        f.write("source\tepisode\tseconds\tkind\twho\twords\n")
        for r in rows:
            ep = r["ep"] + (f" ({r['note']})" if r["note"] else "")
            f.write(f"{hms(r['s'])}\t{ep}\t{r['sec']:.2f}\t{r['kind']}\t{r['who']}\t{r['txt']}\n")
    for k in ("overlap", "backchannel"):
        rs = [r for r in rows if r["kind"] == k]
        print(f"{k}: {len(rs)} places, {sum(r['sec'] for r in rs):.0f} s")
    if tm:
        print(f"cut out of the episode: {cut} places" + ("" if o.keep_cut else " (not listed; --keep-cut lists them)"))
    top = sorted((r for r in rows if r["kind"] == "overlap"), key=lambda r: -r["sec"])[:10]
    if top:
        print("longest overlaps:")
        for r in top:
            print(f"  {hms(r['s'])}  {r['ep'] or '-'}  {r['sec']:.1f} s  {r['who']} came in  {r['txt'][:90]}")
    print("written:", o.out)


if __name__ == "__main__":
    main()
