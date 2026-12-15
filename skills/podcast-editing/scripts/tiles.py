# Rectangles of Zoom tiles in a frame - for `zones` in edl.json (each tile is cropped to 8:9).
#   python tiles.py source.mp4 <time, s> [<time> ...]
# What it does: takes a full-size frame, finds horizontal bands that are "not black" (brightness > 8) and pieces
#   across the width inside each band. Prints bands (y from-to, height), pieces (x from-to, width) and the 8:9 crop
#   width for that height.
# Limitations: tiles that touch each other come out as one piece (two rows of 590 px become one band of 1184, two tiles
#   of 1052 px one piece of 2104). Then split the piece by the 16:9 proportion (tile width = height x 16 / 9) and check
#   against the frame (ffmpeg -ss T -frames:v 1 -vf scale=720:-1, look at it with the Read tool). Place the crop on the
#   face rather than in the centre if the person is not sitting in the middle of the tile.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import os, re, shutil, subprocess, sys
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
    sys.exit("usage: python tiles.py source.mp4 <time, s> [<time> ...]")
FF = ffmpeg_path()
src = os.path.expanduser(sys.argv[1])
r = subprocess.run([FF, "-hide_banner", "-i", src], capture_output=True, text=True)
W, H = map(int, re.search(r"Video:.*?, (\d{3,5})x(\d{3,5})", r.stderr).groups())
for t in sys.argv[2:]:
    r = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-ss", t, "-i", src, "-frames:v", "1", "-vf", "format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    m = np.frombuffer(r.stdout, dtype=np.uint8).reshape(H, W) > 8
    rows = m.mean(1) > 0.05
    print(f"frame {t} s ({W}x{H})")
    y = 0
    while y < H:
        if not rows[y]:
            y += 1; continue
        y1 = y
        while y1 < H and rows[y1]:
            y1 += 1
        if y1 - y >= 50:
            cols = m[y:y1].mean(0) > 0.3
            segs, x = [], 0
            while x < W:
                if not cols[x]:
                    x += 1; continue
                x1 = x
                while x1 < W and cols[x1]:
                    x1 += 1
                if x1 - x > 100:
                    segs.append((x, x1))
                x = x1
            print(f"  band y {y}-{y1} (height {y1 - y}, 8:9 crop width {round((y1 - y) * 8 / 9)}):",
                  ", ".join(f"x {a}-{b} ({b - a})" for a, b in segs))
        y = y1
