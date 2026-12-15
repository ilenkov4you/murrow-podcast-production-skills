# The H.264 encoder for build.py and shorts.py, with matching ffmpeg arguments, on any machine.
#   VIDEO_ENCODER=h264_videotoolbox|h264_nvenc|libx264 - force one. Default: the first that works of
#   h264_videotoolbox on macOS (hardware, fast), h264_nvenc with an NVIDIA GPU, libx264 everywhere else.
#   X264_PRESET=veryfast|faster|medium|slow - libx264 speed against file size (default medium).
import os, re, subprocess, sys

_cache = {}


def _works(ff, enc):
    r = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=320x240:d=0.2:r=25",
                        "-c:v", enc, "-pix_fmt", "yuv420p", "-f", "null", "-"], capture_output=True)
    return r.returncode == 0


def pick(ff):
    if ff in _cache:
        return _cache[ff]
    enc = os.environ.get("VIDEO_ENCODER")
    if not enc:
        cands = (["h264_videotoolbox"] if sys.platform == "darwin" else ["h264_nvenc"]) + ["libx264"]
        enc = next((e for e in cands if _works(ff, e)), None)
        if not enc:
            sys.exit(f"no H.264 encoder works in {ff}: install an ffmpeg with libx264 or set FFMPEG")
    print("video encoder:", enc)
    _cache[ff] = enc
    return enc


def hwaccel(enc):
    """Hardware decoding of the source next to the Mac's hardware encoder; software decoding otherwise."""
    return ["-hwaccel", "videotoolbox"] if enc == "h264_videotoolbox" else []


def encode_args(enc, bitrate, maxrate=None, bufsize=None):
    """Arguments for -c:v. Hardware encoders get a bitrate; libx264 gets a quality target (CRF 20) capped by maxrate."""
    if enc == "libx264":
        mr = maxrate or bitrate
        return ["-c:v", "libx264", "-preset", os.environ.get("X264_PRESET", "medium"), "-crf", "20",
                "-maxrate", mr, "-bufsize", bufsize or mr, "-profile:v", "high"]
    a = ["-c:v", enc, "-b:v", bitrate]
    if maxrate:
        a += ["-maxrate", maxrate, "-bufsize", bufsize or maxrate]
    if enc == "h264_nvenc":
        a += ["-preset", "p5"]
    return a + ["-profile:v", "high"]


def filter_script(ff, path):
    """A long filtergraph read from a file: -/filter_complex since ffmpeg 7; -filter_complex_script is gone in ffmpeg 8."""
    r = subprocess.run([ff, "-hide_banner", "-version"], capture_output=True, text=True)
    m = re.search(r"version n?(\d+)\.", r.stdout)
    return ["-filter_complex_script", path] if m and int(m.group(1)) < 7 else ["-/filter_complex", path]


def filter_path(p):
    """A file path inside an ffmpeg filter (fontfile=, ass=, fontsdir=): Windows drive letters need C\\:/..."""
    if os.name == "nt":
        p = p.replace("\\", "/").replace(":", "\\:")
    return p
