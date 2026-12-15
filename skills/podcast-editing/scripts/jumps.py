# Zoom layout changes: jumps in the difference between neighbouring frames over the whole stretch of a recording.
# One frame per minute does not find short layouts: a recording can have several layouts within ten minutes,
# some shorter than 1.5 seconds.
#   python jumps.py source.mp4 <start, s> <duration, s> [--thr 12] [--block 500]
# What it does: decodes the stretch at 25 fps, scales it down to 288x159 grayscale and prints the time of every frame
#   where the mean difference from the previous frame is above --thr (jumps closer than 4 frames - one line).
# Frames are read from ffmpeg in blocks of --block frames (500 frames - about 90 MB), so memory is enough for any
#   stretch (reading a whole hour into memory would need about 15 GB).
# Output: "source time - jump strength". These are candidates for zone boundaries (`zones` in edl.json): look at the
#   layout between them in frames (ffmpeg -ss T -frames:v 1) and measure tile rectangles with tiles.py. A jump can also
#   happen without a layout change: someone turned the camera off, stood up, moved sharply.
# Heavy step (video decoding): don't run it while Whisper is running. An hour of recording takes about 4.5 minutes
#   on an idle M1 MacBook Air; run it in the background with bg.sh and wait with bgwait.sh.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, os, shutil, subprocess, sys
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


a = argparse.ArgumentParser()
a.add_argument("src"); a.add_argument("start", type=float); a.add_argument("dur", type=float)
a.add_argument("--thr", type=float, default=12)
a.add_argument("--block", type=int, default=500, help="frames per read")
o = a.parse_args()
sys.stdout.reconfigure(line_buffering=True)
FF = ffmpeg_path()
W, H = 288, 159
FR = W * H
p = subprocess.Popen([FF, "-hide_banner", "-loglevel", "error", "-ss", str(o.start), "-t", str(o.dur), "-i", os.path.expanduser(o.src),
                      "-vf", f"fps=25,scale={W}:{H},format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
prev, n, last, found = None, 0, -99, []  # n - number of frames read
print(f"stretch {o.start}-{o.start + o.dur} s, threshold {o.thr}")
while True:
    buf = p.stdout.read(FR * o.block)
    k = len(buf) // FR
    if k == 0:
        break
    f = np.frombuffer(buf[:k * FR], dtype=np.uint8).reshape(k, H, W).astype(np.float32)
    if prev is not None:
        f = np.concatenate([prev[None], f])
    d = np.abs(np.diff(f, axis=0)).mean((1, 2))
    base = n if prev is not None else n + 1  # number of the frame where difference d[0] ends
    for j in np.where(d > o.thr)[0]:
        i = base + int(j)  # the frame after the jump
        if i - last > 3:
            print(f"{o.start + i / 25:.2f} jump {d[j]:.1f}")
        last = i
    prev = f[-1]
    n += k
p.wait()
print(f"frames {n}")
