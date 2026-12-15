# Vertical 9:16 clips from a Zoom recording of two people side by side: the layout.left crop on top, the layout.right
# crop below (point layout.left at the guest's tile to have the guest on top), burned-in subtitles from Whisper words.
#   python shorts.py shorts.json [id ...]
# shorts.json: src, words, words_offset, fixes (as in edl.json), font (path to a .ttf/.otf), font_name,
#   layout: {left: {crop_x, crop_y, crop_w, crop_h}, right: {...}} - a 9:8 crop of each tile in source pixels
#   (defaults crop_y 390, crop_w 912, crop_h 810), title_text and title_plate (colors of the title plate, ASS &HAABBGGRR),
#   end_text, end_card (image), end_bg, audio_pre, out_dir, shorts: [{id, title, parts: [[s, e], ...]}] in source time.
#   See examples/shorts.example.json next to the skill.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, os, re, shutil, subprocess, sys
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


if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit("usage: python shorts.py shorts.json [id ...]  (format: see the header of this script)")
FF = ffmpeg_path()
FPS = 25
S = json.load(open(sys.argv[1]))
only = set(sys.argv[2:])
BASE = os.path.dirname(os.path.abspath(sys.argv[1]))
OUT = os.path.join(BASE, S.get("out_dir", "out"), "shorts")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.expanduser(S["src"])
font = os.path.expanduser(S["font"])
fontname = S.get("font_name", "Montserrat")
TT = S.get("title_text", "&H00FFFFFF")  # color of the hook title text (ASS, &HAABBGGRR); default white
TP = S.get("title_plate", "&H00202020")  # color of the title plate; default near-black
raw = json.load(open(os.path.expanduser(S["words"])))
off = float(S.get("words_offset", 0))
WORDS = [(w["s"] + off, w["e"] + off, w["w"]) for sg in raw["segments"] for w in sg.get("words", [])]
snap = lambda t: round(round(t * FPS) / FPS, 4)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2500:])
    return r


def ass_time(t):
    return f"{int(t)//3600}:{int(t)%3600//60:02d}:{int(t)%60:02d}.{int(round((t%1)*100))%100:02d}"


def make_ass(parts, path, title, total):
    seq, base = [], 0.0
    for s, e in parts:
        seq += [(base + ws - s, base + min(we, e) - s, ww) for ws, we, ww in WORDS if s <= ws < e]
        base += e - s
    cues, cur = [], []
    for w in seq:
        if cur:
            txt = "".join(x[2] for x in cur).strip()
            if len(txt) + len(w[2]) > 26 or w[0] - cur[-1][1] > 0.5 or txt.endswith((".", "?", "!")) or (txt.endswith(",") and len(txt) >= 14):
                cues.append(cur); cur = []
        cur.append(w)
    if cur:
        cues.append(cur)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{fontname},74,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,5,60,60,0,1
Style: Title,{fontname},60,{TT},{TT},{TP},{TP},-1,0,0,0,100,100,0,0,3,14,0,8,60,60,70,1
Style: End,{fontname},56,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,24,0,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    fixes = S.get("fixes", [])
    for c in cues:
        txt = "".join(x[2] for x in c).strip()
        for a_, b_ in fixes:
            txt = re.sub(a_, b_, txt)
        txt = re.sub(r"\s+", " ", txt).strip()
        if not txt:
            continue
        if not lines:
            txt = txt[0].upper() + txt[1:]
        lines.append(f"Dialogue: 0,{ass_time(c[0][0])},{ass_time(max(c[-1][1], c[0][0]+0.4))},Sub,,0,0,0,,{{\\pos(540,960)}}{txt}")
    if title:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(min(4.0, total))},Title,,0,0,0,,{{\\fad(200,300)}}{title}")
    end_txt = S.get("end_text", "")
    if end_txt:
        lines.append(f"Dialogue: 2,{ass_time(total-2.5)},{ass_time(total)},End,,0,0,0,,{{\\fad(250,0)}}{end_txt}")
    open(path, "w").write(head + "\n".join(lines) + "\n")


def crop(side):
    """9:8 crop of a tile in source pixels: crop_x is required, the rest default to the values of the original setup."""
    return f"crop={side.get('crop_w', 912)}:{side.get('crop_h', 810)}:{side['crop_x']}:{side.get('crop_y', 390)}"


L, R = S["layout"]["left"], S["layout"]["right"]
for sh in S["shorts"]:
    sid = str(sh["id"])
    if only and sid not in only:
        continue
    parts = [tuple(map(snap, p)) for p in sh["parts"]]
    total = sum(e - s for s, e in parts)
    ass = os.path.join(OUT, f"short-{sid}.ass")
    make_ass(parts, ass, sh.get("title", ""), total)
    # sound: pieces with fades, loudness -14 LUFS
    pieces = []
    for i, (s, e) in enumerate(parts):
        p = os.path.join(OUT, f"_a{sid}_{i}.wav")
        run([FF, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(s), "-t", str(e - s), "-i", SRC, "-vn", "-ac", "1",
             "-ar", "48000", "-af", f"afade=t=in:d=0.02,afade=t=out:st={e-s-0.03}:d=0.03", p])
        pieces.append(p)
    lst = os.path.join(OUT, f"_a{sid}.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in pieces))
    cat = os.path.join(OUT, f"_a{sid}.wav")
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", cat])
    pre = S.get("audio_pre", "highpass=f=70,acompressor=threshold=0.0794:ratio=3:attack=8:release=200:knee=6")
    r = run([FF, "-hide_banner", "-i", cat, "-af", f"{pre},loudnorm=print_format=json", "-f", "null", "-"])
    gain = -14 - float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
    for _ in range(3):
        ln = f"{pre},volume={gain:.2f}dB,alimiter=limit=0.794:attack=5:release=60:level=false"
        r = run([FF, "-hide_banner", "-i", cat, "-af", f"{ln},loudnorm=print_format=json", "-f", "null", "-"])
        got = float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
        if abs(got + 14) < 0.3:
            break
        gain += -14 - got
    # video: pieces selected by frames
    m0 = parts[0][0]
    sel = "+".join(f"between(t,{s-m0:.4f},{e-m0-0.001:.4f})" for s, e in parts)
    fc = (f"[0:v]fps={FPS},select='{sel}',setpts=N/{FPS}/TB,format=yuv420p,split=2[a][b];"
          f"[a]{crop(L)},scale=1080:960:flags=lanczos[t];"
          f"[b]{crop(R)},scale=1080:960:flags=lanczos[u];"
          f"[t][u]vstack=2,drawbox=x=0:y=957:w=1080:h=6:color=0x111111:t=fill,"
          f"ass='{vc.filter_path(ass)}':fontsdir='{vc.filter_path(os.path.dirname(font))}'[v0];")
    card = S.get("end_card")
    extra = []
    if card:  # ending: the identity card on the podcast's background color
        extra = ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", os.path.expanduser(card)]
        fc += (f"[2:v]scale=1080:-1,pad=1080:1920:0:(oh-ih)/2:color={S.get('end_bg', '0x161616')},format=yuva420p,"
               f"fade=t=in:st={total-2.5:.2f}:d=0.35:alpha=1[cd];[v0][cd]overlay=0:0:shortest=1,"
               f"fade=t=out:st={total-0.4:.2f}:d=0.4[v]")
    else:
        fc += f"[v0]fade=t=out:st={total-0.4:.2f}:d=0.4[v]"
    dst = os.path.join(OUT, f"short-{sid}.mp4")
    enc = vc.pick(FF)
    run([FF, "-y", "-hide_banner", "-loglevel", "error", *vc.hwaccel(enc), "-ss", str(m0), "-t", f"{parts[-1][1]-m0+0.5:.3f}",
         "-i", SRC, "-i", cat, *extra, "-filter_complex", fc, "-map", "[v]", "-map", "1:a", "-af", ln + ",afade=t=out:st=" + f"{total-0.4:.2f}:d=0.4",
         *vc.encode_args(enc, "8M", None if enc != "libx264" else "12M", "16M"), "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.3f}", dst])
    for p in pieces + [lst, cat]:
        os.remove(p)
    print(f"clip {sid}: {total:.1f} s -> {dst}")
