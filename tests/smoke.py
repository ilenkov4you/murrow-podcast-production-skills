# End-to-end check of the scripts on a short speech file: a synthetic two-tile "Zoom" video with that speech,
# Whisper with word timestamps, re-transcription of a gap, the mp3, the 16:9 video, subtitles and one vertical clip.
# Runs on macOS, Linux and Windows; GitHub Actions runs it on all three (.github/workflows/smoke.yml).
#   python tests/smoke.py <speech audio> [workdir]
# Start it with the Python of the environment from setup.sh; the model comes from WHISPER_MODEL (tiny is enough).
import glob, json, os, re, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ED = os.path.join(ROOT, "skills", "podcast-editing", "scripts")
TR = os.path.join(ROOT, "skills", "podcast-transcription", "scripts")
PY = sys.executable


def ffmpeg():
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    sys.exit("ffmpeg not found")


def font():
    """Any .ttf of the system: the scripts take a font path, and the test only needs one that exists."""
    pats = {"darwin": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/*.ttf", "/System/Library/Fonts/*.ttf"],
            "win32": ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/*.ttf"]}.get(
        sys.platform, ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/**/*.ttf"])
    for p in pats:
        hit = sorted(glob.glob(p, recursive=True))
        if hit:
            return hit[0].replace("\\", "/")
    sys.exit("no .ttf font found")


def run(*args, **kw):
    t = time.time()
    print("$", " ".join(str(a) for a in args[:4]), "...", flush=True)
    r = subprocess.run([str(a) for a in args], text=True, capture_output=True, **kw)
    print(r.stdout[-1500:], r.stderr[-1500:] if r.returncode else "", f"[{time.time() - t:.1f} s]", flush=True)
    if r.returncode:
        sys.exit(f"FAILED: {args[1] if len(args) > 1 else args[0]}")
    return r


def duration(ff, f):
    r = subprocess.run([ff, "-hide_banner", "-i", f], capture_output=True, text=True)
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def loudness(ff, f):
    r = subprocess.run([ff, "-hide_banner", "-i", f, "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    j = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    return float(j["input_i"]), float(j["input_tp"])


speech = os.path.abspath(sys.argv[1])
W = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="podcast-smoke-")
os.makedirs(W, exist_ok=True)
FF = ffmpeg()
FONT = font()
print("python", sys.version.split()[0], "| ffmpeg", FF, "| font", FONT, "| workdir", W, flush=True)

# 1. A "Zoom recording": 1920x1080, two tiles side by side, the speech twice with a pause between.
n = duration(FF, speech)
src = os.path.join(W, "source.mp4")
total = 2 * n + 3
run(FF, "-y", "-hide_banner", "-loglevel", "error",
    "-f", "lavfi", "-i", f"testsrc2=s=960x540:r=25:d={total}", "-f", "lavfi", "-i", f"smptebars=s=960x540:r=25:d={total}",
    "-i", speech, "-i", speech, "-filter_complex",
    "[0:v][1:v]hstack=2,pad=1920:1080:0:270[v];"
    f"[2:a]aresample=48000,pan=stereo|c0=c0|c1=c0,apad=pad_dur=1[a1];[3:a]aresample=48000,pan=stereo|c0=c0|c1=c0,adelay=1000:all=1[a2];"
    "[a1][a2]concat=n=2:v=0:a=1,apad[a]",
    "-map", "[v]", "-map", "[a]", "-t", str(total), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", src)
wav = os.path.join(W, "interview-16k.wav")
run(FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", wav)

# 2. Whisper with word timestamps, the gap search and a re-transcription with a patch.
words = os.path.join(W, "words.json")
run(PY, "-I", os.path.join(ED, "trw.py"), wav, words, "--lang", "en", "--prompt", "Podcast.")
WJ = json.load(open(words, encoding="utf-8"))
ws = [w for s in WJ["segments"] for w in s["words"]]
print(len(ws), "words:", "".join(w["w"] for w in ws)[:200], flush=True)
assert len(ws) >= 10, "Whisper returned too few words"
run(PY, "-I", os.path.join(ED, "gaps.py"), words, wav, "0")
a, b = ws[3]["e"], ws[5]["s"] + 0.01
run(PY, "-I", os.path.join(ED, "regap.py"), "transcribe", wav, "0", os.path.join(W, "regap.json"), f"{a:.2f}-{b:.2f}",
    "--words", words, "--prompt", "Podcast.")
final = os.path.join(W, "words-final.json")
run(PY, "-I", os.path.join(ED, "regap.py"), "patch", words, os.path.join(W, "regap.json"), final, "--words-offset", "0")
run(PY, "-I", os.path.join(ED, "text_out.py"), "source", final, os.path.join(W, "text.txt"))

# 3. The episode: teaser, title card with text, main part with one cut (cross-faded), room sound in the pause,
#    outro music over the title card, mp3, 16:9 video, subtitles.
cut = ws[len(ws) // 2]["s"]
music = os.path.join(W, "music.wav")
run(FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=330:d=6:sample_rate=48000", music)
edl = {"src": src, "words": final, "words_offset": 0, "name": "smoke", "out_dir": "out",
       "teaser": [[round(ws[0]["s"], 2), round(ws[min(6, len(ws) - 1)]["e"], 2)]],
       "keep": [[0.2, round(cut - 0.5, 2)], [round(cut, 2), round(total - 0.3, 2)]],
       "card_sec": 2.0, "mp3_gap_sec": 1.0,
       "card": {"bg": "0x161616", "font_bold": FONT, "font_regular": FONT,
                "lines": [["Smoke Test", 80, True, -60], ["Episode 1: it works", 40, False, 40]]},
       "outro_music": {"file": music, "start": 0, "end": 3.0, "fade_out_at": 2.0, "rel_db": -4},
       "mp3_tags": {"title": "Smoke test", "artist": "podcast-editor"},
       "fixes": [["^Thanks for watching\\.?$", ""]],
       "layout": {"font": FONT, "label_size": 34, "left_name": "Host", "right_name": "Guest"},
       "zones": [{"from": 0, "to": 99999, "left": [0, 270, 480, 540], "right": [960, 270, 480, 540]}]}
json.dump(edl, open(os.path.join(W, "edl.json"), "w", encoding="utf-8"), indent=1)
run(PY, "-I", os.path.join(ED, "build.py"), os.path.join(W, "edl.json"))
out = os.path.join(W, "out")
mp3, mp4, srt = (os.path.join(out, f) for f in ("smoke.mp3", "smoke-16x9.mp4", "smoke.srt"))
for f in (mp3, mp4, srt, os.path.join(out, "timemap.json")):
    assert os.path.exists(f) and os.path.getsize(f) > 0, f"missing {f}"
i, tp = loudness(FF, mp3)
print(f"mp3: {duration(FF, mp3):.2f} s, {i:.2f} LUFS, peak {tp:.2f} dBTP", flush=True)
assert abs(i + 16) < 1.0 and tp <= -0.9, "mp3 loudness or peak off target"
i, tp = loudness(FF, mp4)
print(f"video: {duration(FF, mp4):.2f} s, {i:.2f} LUFS, peak {tp:.2f} dBTP", flush=True)
assert abs(i + 14) < 1.0, "video loudness off target"
TM = json.load(open(os.path.join(out, "timemap.json"), encoding="utf-8"))
for f, key in ((mp3, "mp3_len"), (mp4, "video_len")):  # cross-fades keep the length; the outro adds exactly its stretch
    assert abs(duration(FF, f) - TM[key]) < 0.1, f"{os.path.basename(f)}: {duration(FF, f):.2f} s, timemap {TM[key]:.2f} s"
assert TM["outro_mp3"] == 3.0 and TM["outro_video"] == 3.0, "outro length is not in timemap.json"
print(open(srt, encoding="utf-8").read()[:300], flush=True)

# 4. One vertical clip with burned-in subtitles.
shorts = {"src": src, "words": final, "words_offset": 0, "out_dir": "out", "font": FONT,
          "font_name": "Arial" if sys.platform != "linux" else "DejaVu Sans", "end_text": "Full episode - link in the profile",
          "layout": {"left": {"crop_x": 0, "crop_y": 300, "crop_w": 540, "crop_h": 480},
                     "right": {"crop_x": 1100, "crop_y": 300, "crop_w": 540, "crop_h": 480}},
          "shorts": [{"id": 1, "title": "Does it work everywhere?", "parts": [[round(ws[0]["s"], 2), round(ws[-1]["e"], 2)]]}]}
json.dump(shorts, open(os.path.join(W, "shorts.json"), "w", encoding="utf-8"), indent=1)
run(PY, "-I", os.path.join(ED, "shorts.py"), os.path.join(W, "shorts.json"))
clip = os.path.join(out, "shorts", "short-1.mp4")
assert os.path.exists(clip) and os.path.getsize(clip) > 0, "missing the vertical clip"
print(f"clip: {duration(FF, clip):.2f} s", flush=True)

# 5. Speakers from separate tracks: the host says the first half, the guest the second.
t0, t1 = os.path.join(W, "host.wav"), os.path.join(W, "guest.wav")
run(FF, "-y", "-hide_banner", "-loglevel", "error", "-i", speech, "-af", f"aresample=48000,apad", "-t", str(total), t0)
run(FF, "-y", "-hide_banner", "-loglevel", "error", "-i", speech, "-af", f"aresample=48000,adelay={int((n + 1) * 1000)}:all=1,apad",
    "-t", str(total), t1)
run(PY, "-I", os.path.join(ED, "speakers.py"), "prepare", W, "--track", f"Host={t0}", "--track", f"Guest={t1}", "--lang", "en")
run(PY, "-I", os.path.join(ED, "speakers.py"), "assign", W, "--edl", "edl.json")
open(os.path.join(W, "speakers", "head.md"), "w", encoding="utf-8").write("# Smoke test\n")
md = os.path.join(W, "transcript.md")
run(PY, "-I", os.path.join(ED, "speakers.py"), "render", W, md)
text = open(md, encoding="utf-8").read()
print(text[:600], flush=True)
assert "**Host**" in text and "**Guest**" in text, "speakers were not told apart"
print("SMOKE TEST PASSED", flush=True)
