# Picture sync of the finished video against the Zoom source: an episode frame against the source crop at s-2...s+2 frames.
#   python sync.py edl.json out/<name>-16x9.mp4 [T ...] [--side left|right|both] [--even 10] [--timemap out/timemap.json]
# Why: "frame count x 0.04 = sound length" does not catch a frame lost in the middle and added at the end. A lost frame
#   at the join after a short Zoom layout made the picture after the join run one frame ahead of the sound; this check
#   finds that.
# Points: episode time T in seconds. Without T the script picks them itself: the middle of every teaser piece, 1 s after
#   every cut in the main part, 0.2 s after every layout change (`zones`), --even points spread evenly and 1.5 s before the end.
# How it compares: half of the episode frame (without the name label and the middle bar) and the same area of the source
#   crop by the zone rectangle from edl.json, both grayscale, scaled down to 90x94; mean difference at shifts
#   -2...+2 frames. Source time comes from timemap.json (by default from the out folder next to edl.json).
# Output: a line per point - the best shift and the differences. 0 - the picture is in place; +-1 or more - a frame
#   was lost or added somewhere before this point: look at the neighbouring points and frames. "no motion" - the
#   difference is almost the same at every shift; "little motion" - two shifts are almost equally good (closer than TIE).
#   Such points tell nothing. Exit code 1 if at least one point is shifted. A 52-minute episode with 49 points takes
#   about a minute and a half and 350 MB of memory.
# Self-test: the same check with the "keep" pieces of a copy of timemap.json moved by one frame (`--timemap`) must show
#   "SHIFT +1" or "SHIFT -1" (depending on the direction) at every point with motion in the main part.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, os, re, shutil, subprocess, sys
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


FF = ffmpeg_path()
FPS = 25
a = argparse.ArgumentParser()
a.add_argument("edl"); a.add_argument("video"); a.add_argument("t", nargs="*", type=float)
a.add_argument("--side", choices=["left", "right", "both"], default="both")
a.add_argument("--even", type=int, default=10, help="points spread evenly over the main part if no T is given")
a.add_argument("--timemap", default=None)
o = a.parse_args()
sys.stdout.reconfigure(line_buffering=True)
E = json.load(open(o.edl))
base = os.path.dirname(os.path.abspath(o.edl))
T = json.load(open(o.timemap or os.path.join(base, E.get("out_dir", "out"), "timemap.json")))
SRC = os.path.expanduser(E["src"])
teaser, keep, off0 = T["teaser"], T["keep"], T["main_offset_video"]
vlen = T["video_len"] - T.get("outro_video", 0)  # the outro card after the last words has no source frames


def zone_at(t):  # as in build.py
    for z in E["zones"]:
        if z["from"] <= t < z["to"]:
            return z
    return E["zones"][-1]


def size(f):
    r = subprocess.run([FF, "-hide_banner", "-i", f], capture_output=True, text=True)
    return tuple(map(int, re.search(r"Video:.*?, (\d{3,5})x(\d{3,5})", r.stderr).groups()))


SW, SH = size(SRC)
VW, VH = size(o.video)


def grab(f, t, w, h, span=0.2):
    """Frames of a file from t-span to t+span with their time (-copyts keeps the original time, not time from the seek point)."""
    n = int(round(2 * span * FPS)) + 3
    r = subprocess.run([FF, "-hide_banner", "-ss", f"{max(t - span, 0):.3f}", "-copyts", "-i", f, "-frames:v", str(n),
                        "-vf", "showinfo,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    ts = [float(x) for x in re.findall(rb"pts_time:\s*([0-9.]+)", r.stderr)]
    fr = np.frombuffer(r.stdout, dtype=np.uint8).reshape(-1, h, w)
    return list(zip(ts, fr))


def nearest(fs, t):
    return min(fs, key=lambda x: abs(x[0] - t))


def shrink(img, x0, y0, w0, h0, tw=90, th=94):
    sub = img[int(round(y0)):int(round(y0 + h0)), int(round(x0)):int(round(x0 + w0))]
    ys = np.linspace(0, sub.shape[0], th + 1).astype(int)
    xs = np.linspace(0, sub.shape[1], tw + 1).astype(int)
    r = np.add.reduceat(sub, ys[:-1], axis=0) / np.diff(ys)[:, None]
    return np.add.reduceat(r, xs[:-1], axis=1) / np.diff(xs)[None, :]


# area of a 960x1080 half without the name label (y from 976) and the middle bar
CX, CY, CW, CH = 30, 20, 900, 940
TIE = 0.1  # if the second-best shift is closer than this to the best one - "can't tell"; a real one-frame shift gave a gap from 0.3
sides = ["left", "right"] if o.side == "both" else [o.side]


def where(t):
    """Episode time -> (source time, zone) or None (title card, outside the episode)."""
    acc = 0.0
    for s, e in teaser:
        if acc <= t < acc + (e - s):
            return s + t - acc, zone_at(s)  # build.py uses the zone of its start for a teaser piece
        acc += e - s
    off = off0
    for s, e in keep:
        if off <= t < off + (e - s):
            src = s + t - off
            return src, zone_at(src)
        off += e - s
    return None


pts = [(t, "given") for t in o.t]
if not pts:
    acc = 0.0
    for s, e in teaser:
        pts.append((acc + (e - s) / 2, "teaser")); acc += e - s
    off = off0
    for i, (s, e) in enumerate(keep):
        if i and e - s > 0.4:
            pts.append((off + min(1.0, (e - s) / 2), "after cut"))
        for z in E["zones"]:
            if s < z["from"] < e and min(e, z["to"]) - z["from"] > 0.3:
                pts.append((off + z["from"] - s + 0.2, "layout change"))
        off += e - s
    for k in range(o.even):
        pts.append((off0 + 2 + (vlen - off0 - 4) * (k + 0.5) / o.even, "even"))
    pts.append((vlen - 1.5, "end"))
    pts = sorted({round(t * FPS) / FPS: why for t, why in pts}.items())

bad = still = good = 0
for t, why in pts:
    w = where(t)
    if w is None:
        print(f"{t:8.2f}  not in the teaser or the main part - skipped")
        continue
    s, z = w
    vt, out = nearest(grab(o.video, t, VW, VH, 0.1), t)
    out = out.astype(np.float32)
    srcf = grab(SRC, s, SW, SH)
    halves = {side: shrink(out, (0 if side == "left" else 960) + CX, CY, CW, CH) for side in sides}
    res = []
    for k in range(-2, 3):
        sk = s + k / FPS
        st, fr = nearest(srcf, sk)
        zk = zone_at(sk) if t >= off0 else z  # in the main part every frame has its own zone
        dd = []
        for side in sides:
            x, y, ww, hh = zk[side]
            sx, sy = ww / 960, hh / 1080
            b_ = shrink(fr.astype(np.float32), x + CX * sx, y + CY * sy, CW * sx, CH * sy)
            dd.append(np.abs(halves[side] - b_).mean())
        res.append((float(np.mean(dd)), k))
    best, second = sorted(res)[:2]
    spread = max(d for d, _ in res) - best[0]
    if spread < 0.3:
        verdict = "no motion"; still += 1
    elif second[0] - best[0] < TIE:  # two shifts almost equally good: little motion, can't tell
        verdict = f"little motion ({best[1]:+d} or {second[1]:+d})"; still += 1
    elif best[1] == 0:
        verdict = "0"; good += 1
    else:
        verdict = f"SHIFT {best[1]:+d} frames - check the frames"; bad += 1
    hm = f"{int(t) // 3600}:{int(t) % 3600 // 60:02d}:{t % 60:05.2f}"
    print(f"{hm}  source {s:9.2f}  {why:15s}  {verdict}  (" +
          ", ".join(f"{k:+d}: {d:.2f}" for d, k in sorted(res, key=lambda r: r[1])) + ")")
print(f"total: shift 0 - {good}, no or little motion - {still}, shifted - {bad}")
sys.exit(1 if bad else 0)
