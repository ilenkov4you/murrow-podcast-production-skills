# Build a podcast episode from a Zoom recording of two people side by side, following the cut plan (edl.json).
#   python build.py edl.json [--only audio|video|srt] [--track video|mp3] [--preview SEC]
#   --track - sound of one track only: video (out/audio-video.m4a) or mp3 (out/<name>.mp3); without it - both.
#   Once an episode is published, its mp3 is final, and rebuilding the video sound without --track video would
#   overwrite it. Build progress is printed line by line, so a background log can be read during the build and
#   nothing is lost if the build is stopped.
# What it does:
#   1. Sound: cuts the pieces by samples (numpy), teaser + pause + main part. At each join the pieces cross-fade
#      (xfade_ms, default 40 ms, equal power): the piece before runs half the fade past its end and the piece after
#      starts half the fade before its start, so the length of the episode and the video sync do not change; joins
#      used to be a 12 ms fade to zero and back, and the room sound dropped out at every cut. xfade_ms 0 - the old fades.
#      Video gets a pause for the title card (card_sec), mp3 a short pause (mp3_gap_sec); the pause is filled with
#      the room sound of the recording itself (room_tone, default true), not digital silence.
#      Outro music (outro_music) goes after the last words; the video holds the title card (or outro_card) under it.
#      Title music (card_music) is laid into the pause after the teaser after loudness is set,
#      rel_db dB below the speech target, with the same limiter; speech pre-processing (70 Hz high-pass, compressor)
#      does not touch the music.
#   2. Loudness: -14 LUFS for video (YouTube), -16 LUFS for mp3. Measure, exact gain, limiter.
#      Limiter - video_limit and mp3_limit in edl.json (defaults 0.75 and 0.794). If the true peak of the finished file
#      is above max_tp (default -1 dBTP), the sound is built again with a lower limiter, up to four times.
#   3. Video: one ffmpeg pass - teaser, title card, main part (select by frames, 25 fps),
#      16:9 layout from two Zoom tiles (each cropped to 8:9), name labels, H.264 by video_codec.py (videotoolbox on macOS, nvenc with an NVIDIA GPU,
#      otherwise libx264; VIDEO_ENCODER forces one).
#   4. Subtitles .srt from Whisper words with text corrections from edl.json (fixes: [[regex, replacement], ...]),
#      on the video timeline. Corrections without ^ and $ apply to the word stream before it is split into subtitles,
#      corrections with ^ or $ to the text of a single subtitle. The loudness of the finished file is measured, and a
#      deviation of more than LOUD_TOL leads to one more pass with corrected gain.
#   5. timemap.json - how source time maps to episode time (for timestamps in the description and transcript).
#   6. compare_with in edl.json (the mp3 of an earlier episode): loudness and loudness range of both files side by side,
#      so a listener's "this one is louder" can be checked by numbers.
# edl.json keys: see examples/edl.example.json next to the skill.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, sys, os, shutil, subprocess, argparse, re, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import video_codec as vc


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


FF = ffmpeg_path()
FPS = 25
SR = 48000
LOUD_TOL = 0.3  # tolerance for the loudness of the finished file, dB from the target

a = argparse.ArgumentParser()
a.add_argument("edl")
a.add_argument("--only", choices=["audio", "video", "srt"], default=None)
a.add_argument("--track", choices=["video", "mp3"], default=None,
               help="sound of this track only: video - audio-video.m4a, mp3 - <name>.mp3; without it - both")
a.add_argument("--preview", type=float, default=0, help="build only the first N seconds of video (check)")
o = a.parse_args()
sys.stdout.reconfigure(line_buffering=True)  # build progress goes to the log immediately, not when the buffer fills
TRACKS = [t for t in ("video", "mp3") if o.track in (None, t)]
E = json.load(open(o.edl))
BASE = os.path.dirname(os.path.abspath(o.edl))
OUT = os.path.join(BASE, E.get("out_dir", "out"))
os.makedirs(OUT, exist_ok=True)
SRC = os.path.expanduser(E["src"])
NAME = E.get("name", "episode")


def snap(t):  # to the 25 fps frame grid
    return round(round(t * FPS) / FPS, 4)


teaser = [tuple(map(snap, x)) for x in E.get("teaser", [])]  # the teaser can be made of several pieces
keep = [tuple(map(snap, x)) for x in E["keep"]]
card = snap(float(E.get("card_sec", 3.0)))  # the title card is a whole number of frames, or picture and sound drift apart
gap_mp3 = float(E.get("mp3_gap_sec", 1.0))
for s, e in teaser + keep:
    assert e > s, (s, e)
for (s1, e1), (s2, e2) in zip(keep, keep[1:]):
    assert s2 >= e1, f"pieces are out of order: {e1} > {s2}"

tz_len = sum(e - s for s, e in teaser)
main_len = sum(e - s for s, e in keep)
main_off = tz_len + card  # where the main part starts in the video
XF = float(E.get("xfade_ms", 40)) / 1000  # cross-fade at the joins, seconds; 0 - a 12 ms fade to zero and back
ROOM = bool(E.get("room_tone", True))  # fill the pause after the teaser with the room sound of the recording


def outro_len(tag):
    """Length of the outro music for video or mp3 (a whole number of frames, like the title card); 0 without it."""
    M = E.get("outro_music")
    if not M:
        return 0.0
    M = {**M, **M.get(tag, {})}
    return snap(float(M["end"]) - float(M.get("start", 0)))


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        sys.exit("ffmpeg: " + r.stderr[-3000:])
    return r


# ---------- time map ----------
def src2out(t, video=True):
    """Source time -> episode time (main part). None if the piece was cut."""
    off = main_off if video else tz_len + gap_mp3
    for s, e in keep:
        if s <= t < e:
            return off + (t - s)
        off += e - s
    return None


timemap = {"teaser": teaser, "keep": keep, "card_sec": card, "mp3_gap_sec": gap_mp3,
           "teaser_len": tz_len, "main_offset_video": main_off, "main_offset_mp3": tz_len + gap_mp3,
           "outro_video": outro_len("video"), "outro_mp3": outro_len("mp3"),
           "video_len": main_off + main_len + outro_len("video"), "mp3_len": tz_len + gap_mp3 + main_len + outro_len("mp3")}
json.dump(timemap, open(os.path.join(OUT, "timemap.json"), "w"), indent=1)
hms = lambda t: f"{int(t)//3600}:{int(t)%3600//60:02d}:{t%60:05.2f}"
print(f"teaser {tz_len:.1f} s, main part {hms(main_len)} ({len(keep)} pieces), video {hms(main_off+main_len)}")


# ---------- sound ----------
def music_clip(tag, target, lim, key="card_music"):
    """Title or outro music: a stretch of the track with a fade, loudness rel_db below the speech target, limiter as for speech. -> wav or None.
    fade_out_at is counted from the start of the stretch, as in card_music."""
    M = E.get(key)
    if not M:
        return None
    M = {**M, **M.get(tag, {})}  # separate end and fade_out_at for video or mp3, if given
    f = os.path.expanduser(M["file"])
    s0, s1, fo = float(M.get("start", 0)), float(M["end"]), float(M["fade_out_at"])
    if key == "card_music":
        gap = card if tag == "video" else gap_mp3
        assert s1 - s0 <= gap + 1e-6, f"music {s1 - s0} s is longer than the pause {gap} s"
    else:
        s1 = s0 + outro_len(tag)  # the outro is a whole number of frames, so the picture under it ends with the sound
    af = (f"atrim={s0}:{s1},asetpts=PTS-STARTPTS,aformat=sample_rates={SR}:channel_layouts=mono,"
          f"afade=t=in:d={float(M.get('fade_in', 0.02))},afade=t=out:st={fo}:d={s1 - s0 - fo:.3f}")
    r = run([FF, "-hide_banner", "-i", f, "-af", f"{af},loudnorm=print_format=json", "-f", "null", "-"])
    mi = float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
    g = target + float(M.get("rel_db", -2)) - mi
    out = os.path.join(OUT, f"music-{tag}.wav" if key == "card_music" else f"outro-{tag}.wav")
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", f, "-af",
         f"{af},volume={g:.2f}dB,alimiter=limit={lim}:attack=5:release=60:level=false", "-c:a", "pcm_s16le", out])
    print(f"{'music' if key == 'card_music' else 'outro'} {tag}: {mi:.1f} LUFS -> {target + float(M.get('rel_db', -2)):.1f} LUFS, {s1 - s0:.2f} s")
    return out


def room_tone(x, n, rng):
    """n samples of the room sound of the recording: the quietest 20 ms frames above digital silence, taken in runs
    of at least 0.2 s and joined with 20 ms cross-fades in random order (a short loop repeated would be heard).
    x - the source as int16 samples."""
    hop = int(SR * 0.02)
    m = len(x) // hop
    lv = np.empty(m, dtype=np.float32)
    for k in range(0, m, 30000):  # by 10 minutes: an hour of 48 kHz squared at once does not fit in 8 GB beside the rest
        blk = x[k * hop:min(m, k + 30000) * hop].reshape(-1, hop).astype(np.float32) / 32768
        lv[k:k + len(blk)] = 10 * np.log10((blk * blk).mean(1) + 1e-18)
    live = lv > -90  # digital silence is not room sound
    if live.sum() < 10:
        return np.zeros(n, dtype=np.float32)
    quiet = live & (lv < np.percentile(lv[live], 5) + 3)
    runs, i = [], 0
    while i < m:
        if quiet[i]:
            j = i
            while j < m and quiet[j]:
                j += 1
            if j - i >= 10:
                runs.append((i * hop, j * hop))
            i = j
        else:
            i += 1
    if not runs:  # no quiet run of 0.2 s: a noise gate zeroed the pauses, and its room sound is silence
        return np.zeros(n, dtype=np.float32)
    xf = int(SR * 0.02)
    out = np.zeros(0, dtype=np.float32)
    while len(out) < n + xf:
        a, b = runs[rng.integers(len(runs))]
        seg = x[a:b].astype(np.float32) / 32768
        if len(out) >= xf and len(seg) > 2 * xf:
            t = np.linspace(0, np.pi / 2, xf, dtype=np.float32)
            out[-xf:] = out[-xf:] * np.cos(t) + seg[:xf] * np.sin(t)
            seg = seg[xf:]
        out = np.concatenate([out, seg])
    return out[:n]


def audio():
    lo = max(0, min(s for s, e in teaser + keep) - 1)
    hi = max(e for s, e in teaser + keep) + 1
    raw = os.path.join(OUT, "src-audio.wav")
    if not os.path.exists(raw) or E.get("_audio_range") != [lo, hi]:
        run([FF, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{lo}", "-to", f"{hi}", "-i", SRC,
             "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", raw])
    w = wave.open(raw)
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)  # kept as int16: an hour at 48 kHz is 0.35 GB,
    w.close()                                                          # as float32 it would be 0.7 GB more
    fade = int(SR * 0.012)
    ramp = np.linspace(0, 1, fade, dtype=np.float32)
    idx = lambda t: int(round((t - lo) * SR))
    h = int(round(SR * XF / 2))

    def joined(segs):
        """segs: [("src", a, b)] - samples a..b of the source, or [("gap", 0, n)] - n samples of the pause after the teaser.
        The result is exactly as long as the cores laid end to end: a cross-fade borrows its half from the cut material
        on each side, which plan.py has put at the quietest point. Pieces that touch in the source are joined as they are."""
        hj = []  # half-length of the cross-fade at each join; 0 - the old 12 ms fades; -1 - no fade at all
        for (k1, a1, b1), (k2, a2, b2) in zip(segs, segs[1:]):
            if h == 0 or ("gap" in (k1, k2) and not ROOM):
                hj.append(0)
            elif k1 == k2 == "src":
                g = a2 - b1
                hj.append(-1 if abs(g) <= 1 else min(h, g // 2) if g > 0 else h)  # g < 0: teaser pieces out of order
            else:
                hj.append(h)
            if hj[-1] > 0:  # no longer than either core, and only as far as the source reaches
                hj[-1] = min(hj[-1], b1 - a1, b2 - a2, a2 if k2 == "src" else h, len(x) - b1 if k1 == "src" else h)
        out = np.zeros(sum(b - a for _, a, b in segs), dtype=np.float32)
        pos = 0
        for i, (k, a, b) in enumerate(segs):
            hl = hj[i - 1] if i > 0 else 0
            hr = hj[i] if i < len(segs) - 1 else 0
            el, er = max(hl, 0), max(hr, 0)
            if k == "src":
                y = x[a - el:b + er].astype(np.float32)
                y *= 1 / 32768
            elif ROOM:
                y = room_tone(x, b - a + el + er, rng)
            else:
                y = np.zeros(b - a, dtype=np.float32)
            if hl > 0:
                y[:2 * hl] *= np.sin(np.linspace(0, np.pi / 2, 2 * hl, dtype=np.float32))
            elif hl == 0:
                f_ = min(fade, len(y) // 2); y[:f_] *= ramp[:f_]
            if hr > 0:
                y[-2 * hr:] *= np.cos(np.linspace(0, np.pi / 2, 2 * hr, dtype=np.float32))
            elif hr == 0 and len(y) >= 2:
                f_ = min(fade, len(y) // 2); y[-f_:] *= ramp[::-1][-f_:]
            out[pos - el:pos - el + len(y)] += y
            pos += b - a
        return out

    tz_seg = [("src", idx(s), idx(e)) for s, e in teaser]
    mn_seg = [("src", idx(s), idx(e)) for s, e in keep]
    tz_n = sum(b - a for _, a, b in tz_seg)  # where the pause after the teaser starts, in samples
    speech_n = {}
    for tag, gap in (("video", card), ("mp3", gap_mp3)):
        if tag not in TRACKS:
            continue
        rng = np.random.default_rng(0)  # the same room sound on every rebuild, with or without the other track
        y = joined(tz_seg + [("gap", 0, int(round(gap * SR)))] + mn_seg)
        k = int(0.8 * SR)
        y[-k:] *= np.linspace(1, 0, k, dtype=np.float32)  # fade at the end of the episode
        speech_n[tag] = len(y)
        p = os.path.join(OUT, f"edit-{tag}.wav")
        ww = wave.open(p, "wb"); ww.setnchannels(1); ww.setsampwidth(2); ww.setframerate(SR)
        m = SR * 60  # a minute at a time: the whole hour at once takes 2 GB more memory on an 8 GB machine
        for i in range(0, len(y), m):
            ww.writeframes((np.clip(y[i:i + m], -1, 1) * 32767).astype(np.int16).tobytes())
        ww.writeframes(b"\0\0" * int(round(outro_len(tag) * SR)))  # room for the outro music after the last words
        ww.close()
        del y
    # loudness
    pre = E.get("audio_pre", "highpass=f=70")
    max_tp = float(E.get("max_tp", -1.0))  # true peak limit for the finished file, dBTP
    for tag, target, lim, codec in (("video", -14, float(E.get("video_limit", 0.75)), ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]),
                                    ("mp3", -16, float(E.get("mp3_limit", 0.794)), ["-c:a", "libmp3lame", "-b:a", "96k", "-ar", "44100"])):
        if tag not in TRACKS:
            print(f"{tag}: not built (--track {o.track})")
            continue
        src = os.path.join(OUT, f"edit-{tag}.wav")
        # audio_pre once into a 32-bit float wav: the loudness fitting below runs the sound 3-5 times, and with the slow
        # filters audio_check.py may suggest (adeclick: about 2 minutes per hour of sound) that was 12-20 minutes more.
        # Filters that delay the sound (afftdn, firequalizer) are trimmed back by audio_check.py at the end of its chain.
        p_ = "anull"
        if pre and pre != "anull":
            clean = os.path.join(OUT, f"clean-{tag}.wav")
            run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-af", pre, "-c:a", "pcm_f32le", clean])
            src = clean
        # loudness: measure after pre-processing, exact gain to the target and a peak limiter
        r = run([FF, "-hide_banner", "-i", src, "-af", f"{p_},loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json",
                 "-f", "null", "-"])
        m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
        gain = target - float(m["input_i"])
        dst = os.path.join(OUT, f"{NAME}.mp3" if tag == "mp3" else "audio-video.m4a")
        meta = []
        if tag == "mp3":
            for k, v in E.get("mp3_tags", {}).items():
                meta += ["-metadata", f"{k}={v}"]
        # The codec (AAC especially) throws away peaks above the limiter, and by how much depends on how its frames
        # fall on the sound: a title card one second shorter turned the same speech from -1.14 into -0.70 dBTP.
        # So the peak of the finished file is measured, and if it is above max_tp the build repeats with a lower limiter.
        # The loudness of the finished file is measured too: gain is fitted on the sound before the codec and without
        # music, and finished files used to come out 0.4-0.7 dB below the target. A deviation above LOUD_TOL leads to
        # one more pass with corrected gain; the correction stays in later peak retries, and the peak is still kept below max_tp.
        corr, loud_fixed, skip_fit = 0.0, False, False
        for attempt in range(5):
            if skip_fit:  # retry because of the finished file's loudness: gain is already corrected, no fitting needed
                ln = f"volume={gain:.2f}dB,alimiter=limit={lim}:attack=5:release=60:level=false"
                skip_fit = False
            else:
                for _ in range(3):  # the limiter lowers loudness a little - make up for it
                    ln = f"volume={gain:.2f}dB,alimiter=limit={lim}:attack=5:release=60:level=false"
                    r = run([FF, "-hide_banner", "-i", src, "-af", f"{p_},{ln},loudnorm=print_format=json", "-f", "null", "-"])
                    got = float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
                    if abs(got - (target + corr)) < 0.3:
                        break
                    gain += target + corr - got
            # title music in the pause right after the teaser, outro music after the last words (offsets in samples)
            mus = [(w, off) for w, off in ((music_clip(tag, target, lim), tz_n),
                                           (music_clip(tag, target, lim, "outro_music"), speech_n[tag])) if w]
            if mus:
                ins, fc = [], [f"[0:a]{p_},{ln}[s]"]
                for i, (w, off) in enumerate(mus, 1):
                    ins += ["-i", w]
                    fc.append(f"[{i}:a]adelay=delays={off}S:all=1[m{i}]")
                fc.append("[s]" + "".join(f"[m{i}]" for i in range(1, len(mus) + 1)) +
                          f"amix=inputs={len(mus) + 1}:duration=first:normalize=0[a]")
                run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src, *ins, "-filter_complex", ";".join(fc),
                     "-map", "[a]", *codec, *meta, dst])
            else:
                run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-af", f"{p_},{ln}", *codec, *meta, dst])
            r = run([FF, "-hide_banner", "-i", dst, "-af", "loudnorm=print_format=json", "-f", "null", "-"])
            m2 = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
            tp, fi = float(m2["input_tp"]), float(m2["input_i"])
            if tp > max_tp:
                new = lim * 10 ** ((max_tp - 0.2 - tp) / 20)
                print(f"{tag}: peak {tp} dBTP above {max_tp} with limiter {lim:.3f} - retry with limiter {new:.3f}")
                lim = new
                continue
            if not loud_fixed and abs(fi - target) > LOUD_TOL:
                d = target - fi
                print(f"{tag}: finished file {fi} LUFS, target {target} - retry with gain {d:+.2f} dB")
                corr += d; gain += d; loud_fixed = skip_fit = True
                continue
            break
        else:
            print(f"{tag}: WARNING - after five attempts peak {tp} dBTP (limit {max_tp}), loudness {fi} LUFS (target {target})")
        art = E.get("mp3_cover")
        if tag == "mp3" and art:
            jpg = os.path.join(OUT, "mp3-cover.jpg")
            run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", os.path.expanduser(art), "-vf", "scale=1400:1400", "-q:v", "3", jpg])
            tmp = dst + ".tmp.mp3"
            run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", dst, "-i", jpg, "-map", "0:a", "-map", "1:v", "-c", "copy",
                 "-id3v2_version", "3", "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)",
                 "-disposition:v", "attached_pic", tmp])
            os.replace(tmp, dst)
        print(f"{tag}: was {m['input_i']} LUFS (LRA {m['input_lra']}), now {m2['input_i']} LUFS, peak {m2['input_tp']} dBTP, limiter {lim:.3f} -> {dst}")
        prev = E.get("compare_with")
        if tag == "mp3" and prev and not os.path.isfile(os.path.expanduser(prev)):
            print(f"compare: {prev} not found - loudness not compared")
        elif tag == "mp3" and prev:
            # An earlier episode side by side: loudness (LUFS) and loudness range (LRA, LU). Equal LUFS with a different LRA
            # or a brighter voice can still sound louder; the numbers settle whether the target was met.
            r = run([FF, "-hide_banner", "-i", os.path.expanduser(prev), "-af", "loudnorm=print_format=json", "-f", "null", "-"])
            mp = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
            di, dl = float(m2["input_i"]) - float(mp["input_i"]), float(m2["input_lra"]) - float(mp["input_lra"])
            print(f"compare: this {m2['input_i']} LUFS, LRA {m2['input_lra']} LU; {os.path.basename(prev)} {mp['input_i']} LUFS, "
                  f"LRA {mp['input_lra']} LU" + (" - WARNING: loudness differs by more than 0.5 dB" if abs(di) > 0.5 else "")
                  + (f" - loudness range differs by {dl:+.1f} LU (more - quiet and loud passages further apart)" if abs(dl) > 2 else ""))


# ---------- video ----------
def zone_at(t):
    """Zoom layout at source time t: zones with crop rectangles [x, y, w, h] for the left and right half."""
    for z in E["zones"]:
        if z["from"] <= t < z["to"]:
            return z
    return E["zones"][-1]


def layout(inp, out, z):
    """Two Zoom tiles -> two 960x1080 halves (8:9 crop by the zone rectangles) and name labels."""
    L, R = z["left"], z["right"]
    font = vc.filter_path(os.path.expanduser(E["layout"]["font"]))
    fs = E["layout"].get("label_size", 34)
    lab = lambda txt, x: (f"drawtext=fontfile='{font}':text='{txt}':x={x}:y=h-90:fontsize={fs}:fontcolor=white:"
                          f"box=1:boxcolor=black@0.55:boxborderw=14")
    c = lambda r: f"crop={r[2]}:{r[3]}:{r[0]}:{r[1]},scale=960:1080:flags=lanczos"
    return (f"[{inp}]split=2[{out}a][{out}b];"
            f"[{out}a]{c(L)}[{out}l];[{out}b]{c(R)}[{out}r];"
            f"[{out}l][{out}r]hstack=2,drawbox=x=957:y=0:w=6:h=1080:color=0x111111:t=fill,"
            f"{lab(E['layout']['left_name'], 40)},{lab(E['layout']['right_name'], 1000)},setsar=1[{out}]")


def card_filter(inp, out, C=None, length=None):
    """The title card (or the outro card: C is outro_card or card, length is the outro length)."""
    C = C or E["card"]
    length = card if length is None else length
    if C.get("image"):
        return (f"[{inp}]scale=1920:1080,fps={FPS},trim=end_frame={round(length*FPS)},setpts=PTS-STARTPTS,"
                f"fade=t=in:st=0:d=0.4,fade=t=out:st={length-0.5}:d=0.5,"
                f"setsar=1,format=yuv420p[{out}]")
    font_b = vc.filter_path(os.path.expanduser(C["font_bold"])); font_r = vc.filter_path(os.path.expanduser(C["font_regular"]))
    lines = []
    for i, (txt, size, bold, dy) in enumerate(C["lines"]):
        txt = txt.replace(":", "\\:").replace("'", "’")
        lines.append(f"drawtext=fontfile='{font_b if bold else font_r}':text='{txt}':x=(w-text_w)/2:y=(h/2)+({dy}):"
                     f"fontsize={size}:fontcolor={C.get('fg', 'white')}")
    return (f"[{inp}]" + ",".join(lines) +
            f",fade=t=in:st=0:d=0.4,fade=t=out:st={length-0.4}:d=0.4,setsar=1,format=yuv420p[{out}]")


def card_input(C, length):
    """ffmpeg input of a card: the image looped or a plain colour, length seconds."""
    if C.get("image"):
        return ["-loop", "1", "-framerate", str(FPS), "-t", f"{length+1}", "-i", os.path.expanduser(C["image"])]
    return ["-f", "lavfi", "-t", f"{length}", "-i", f"color=c={C.get('bg', '0x161616')}:s=1920x1080:r={FPS}"]


def video():
    selfile = os.path.join(OUT, "select.txt")
    enc = vc.pick(FF); hw = vc.hwaccel(enc)
    inputs, fc, parts = [], [], []
    n = 0
    for i, (s, e) in enumerate(teaser):
        inputs += [*hw, "-ss", f"{s}", "-t", f"{e-s}", "-i", SRC]
        fc.append(f"[{n}:v]fps={FPS},format=yuv420p[t{i}raw]")
        fc.append(layout(f"t{i}raw", f"t{i}", zone_at(s)))
        parts.append(f"t{i}")
        n += 1
    inputs += card_input(E["card"], card)
    fc.append(card_filter(f"{n}:v", "card")); parts.append("card"); n += 1
    # main part: pieces are split at layout zone boundaries, each zone has its own input and crop
    groups = []
    for s, e in keep:
        for z in E["zones"]:
            a, b = max(s, z["from"]), min(e, z["to"])
            if b - a > 0.001:
                if groups and groups[-1][0] is z:
                    groups[-1][1].append((a, b))
                else:
                    groups.append((z, [(a, b)]))
    first_main = len(parts)
    for gi, (z, segs) in enumerate(groups):
        m0 = segs[0][0]
        sel = "+".join(f"between(t,{s-m0:.4f},{e-m0-0.001:.4f})" for s, e in segs)
        inputs += [*hw, "-ss", f"{m0}", "-t", f"{segs[-1][1]-m0+0.5:.3f}", "-i", SRC]
        fc.append(f"[{n}:v]fps={FPS},select='{sel}',setpts=N/{FPS}/TB,format=yuv420p[m{gi}raw]")
        fc.append(layout(f"m{gi}raw", f"m{gi}", z)); parts.append(f"m{gi}"); n += 1
    if teaser:  # soft transition from the teaser to the title card
        last = parts[len(teaser) - 1]
        fc.append(f"[{last}]fade=t=out:st={teaser[-1][1]-teaser[-1][0]-0.3:.3f}:d=0.3[{last}f]")
        parts[len(teaser) - 1] = f"{last}f"
    fc.append(f"[{parts[first_main]}]fade=t=in:st=0:d=0.3[mainf]"); parts[first_main] = "mainf"
    tail = parts[-1]
    tail_len = sum(b - a for a, b in groups[-1][1])
    fc.append(f"[{tail}]fade=t=out:st={tail_len-0.8:.3f}:d=0.8[tailf]"); parts[-1] = "tailf"
    if outro_len("video"):  # the outro music plays over the outro card (outro_card, or the title card)
        oc = E.get("outro_card") or E["card"]
        inputs += card_input(oc, outro_len("video"))
        fc.append(card_filter(f"{n}:v", "outro", oc, outro_len("video"))); parts.append("outro"); n += 1
    # setpts after concat: without it a frame was lost at the join after a short piece (a layout zone of 1.4 seconds),
    # and the picture after the join ran one frame ahead of the sound
    fc.append("".join(f"[{p}]" for p in parts) + f"concat=n={len(parts)}:v=1:a=0,setpts=N/{FPS}/TB[v]")
    open(selfile, "w").write(";\n".join(fc))
    aud = os.path.join(OUT, "audio-video.m4a")
    dst = os.path.join(OUT, f"{NAME}-16x9{'-preview' if o.preview else ''}.mp4")
    lim = ["-t", f"{o.preview}"] if o.preview else []
    cmd = [FF, "-y", "-hide_banner", "-loglevel", "error", "-stats", *inputs, "-i", aud,
           *vc.filter_script(FF, selfile), "-map", "[v]", "-map", f"{n}:a", *lim,
           *vc.encode_args(enc, E.get("vbitrate", "6M"), "9M", "12M"),
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "50",
           "-c:a", "copy", "-movflags", "+faststart", "-shortest", dst]
    print(" ".join(c if " " not in c else f"'{c}'" for c in cmd[:6]), "...")
    subprocess.run(cmd, check=True)
    r = subprocess.run([FF, "-hide_banner", "-i", dst], capture_output=True, text=True)
    print(re.search(r"Duration: [0-9:.]+", r.stderr).group(0), "->", dst)


# ---------- subtitles ----------
def srt():
    raw = json.load(open(os.path.expanduser(E["words"])))
    off = float(E.get("words_offset", 0))
    words = [(w["s"] + off, w["e"] + off, w["w"]) for sg in raw["segments"] for w in sg.get("words", [])]
    fixes = E.get("fixes", [])
    # Corrections with ^ or $ apply to the text of a single subtitle (for example, to drop a subtitle entirely), the rest
    # to the word stream before it is split: a name that falls across two subtitles is then still replaced.
    cue_fixes = [f for f in fixes if f[0].startswith("^") or f[0].endswith("$")]
    flow_fixes = [f for f in fixes if f not in cue_fixes]

    def fix_flow(seq):
        """Corrections to the word stream of a piece; the words a correction touches merge into one, so no subtitle splits them."""
        seq = list(seq)
        for pat, rep in flow_fixes:
            rx, pos = re.compile(pat), 0
            while True:
                text = "".join(w[2] for w in seq)
                mt = rx.search(text, pos)
                if not mt:
                    break
                a_, b_ = mt.span()
                if a_ == b_:
                    pos = a_ + 1
                    continue
                starts, acc = [], 0
                for w in seq:
                    starts.append(acc); acc += len(w[2])
                i = max(k for k in range(len(seq)) if starts[k] <= a_)
                j = max(k for k in range(len(seq)) if starts[k] < b_)
                merged = text[starts[i]:a_] + mt.expand(rep) + text[b_:starts[j] + len(seq[j][2])]
                seq[i:j + 1] = [(seq[i][0], seq[j][1], merged)]
                pos = starts[i] + len(merged)
        return seq

    def tmap(t):
        # teaser
        acc = 0
        for s, e in teaser:
            if s <= t < e:
                return acc + t - s
            acc += e - s
        return None

    def build(seq):  # seq: [(out_s, out_e, text)] of one piece
        cues, cur = [], []
        for w in seq:
            if cur:
                txt = "".join(x[2] for x in cur).strip()
                pause = w[0] - cur[-1][1]
                if (len(txt) + len(w[2]) > 84 or w[1] - cur[0][0] > 6.0 or pause > 0.7
                        or (txt.endswith((".", "?", "!")) and len(txt) > 30)):
                    cues.append(cur); cur = []
            cur.append(w)
        if cur:
            cues.append(cur)
        return cues

    pieces = []
    # the teaser separately, the main part piece by piece (a subtitle does not cross a join)
    for idx, (s, e) in enumerate(teaser):
        base = sum(b - a for a, b in teaser[:idx])
        pieces.append([(base + max(ws, s) - s, base + min(we, e) - s, ww) for ws, we, ww in words
                       if s - 0.12 <= ws < e or (s - 0.5 <= ws < s and we > s + 0.2)])
    # A word after a pause in the words (>= 0.3 s) that starts no earlier than 0.4 s before a piece goes to the start
    # of the piece: Whisper puts the start of the first word after a pause into the silence, plan.py shortens it,
    # and the word fell out. The same rule is in text_out.py episode.
    def piece_of(i):
        ws = words[i][0]
        after_pause = i == 0 or ws - words[i - 1][1] >= 0.3
        for idx, (s, e) in enumerate(keep):
            if s <= ws < e - 0.1 or (after_pause and s - 0.4 <= ws < s):
                return idx
        return None
    owner = [piece_of(i) for i in range(len(words))]
    for idx, (s, e) in enumerate(keep):
        base = main_off + sum(b - a for a, b in keep[:idx])
        pieces.append([(base + max(ws, s) - s, base + min(we, e) - s, ww)
                       for (ws, we, ww), k in zip(words, owner) if k == idx])
    out = []
    for seq in pieces:
        seq_cues = build(fix_flow(seq))
        for c in seq_cues:
            txt = "".join(x[2] for x in c).strip()
            for a_, b_ in cue_fixes:
                txt = re.sub(a_, b_, txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            if not txt:
                continue
            if c is seq_cues[0]:
                txt = txt[0].upper() + txt[1:]
            # wrap onto two lines near the middle
            if len(txt) > 42:
                mid = len(txt) // 2
                sp = [i for i, ch in enumerate(txt) if ch == " "]
                if sp:
                    k = min(sp, key=lambda i: abs(i - mid))
                    txt = txt[:k] + "\n" + txt[k + 1:]
            out.append((c[0][0], max(c[-1][1], c[0][0] + 0.8), txt))
    # no overlaps
    for i in range(len(out) - 1):
        if out[i][1] > out[i + 1][0]:
            out[i] = (out[i][0], out[i + 1][0] - 0.02, out[i][2])
    ts = lambda t: f"{int(t)//3600:02d}:{int(t)%3600//60:02d}:{int(t)%60:02d},{int(round((t%1)*1000))%1000:03d}"
    p = os.path.join(OUT, f"{NAME}.srt")
    with open(p, "w") as f:
        for i, (s, e, t) in enumerate(out, 1):
            f.write(f"{i}\n{ts(s)} --> {ts(e)}\n{t}\n\n")
    print(f"subtitles: {len(out)} -> {p}")


if o.only in (None, "audio"):
    audio()
if o.only in (None, "video"):
    video()
if o.only in (None, "srt"):
    srt()
