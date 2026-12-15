# Episode text from Whisper words, one line per segment. Two modes:
#
# 1. source - text for reading the conversation before cuts: "[h:mm:ss.ss seconds] text" in source time.
#      python text_out.py source words-final.json text.txt [--words-offset N]
#
# 2. episode - episode-text.md, the input for the formatted transcript: "[mm:ss] text" in episode time
#    (out/timemap.json after build.py), only kept pieces, the teaser first and marked "(teaser)",
#    with the corrections from "fixes" in edl.json. The words are the same as in the build.py subtitles: in a piece -
#    those that start no later than 0.1 s before its end. A word after a pause in the words (>= 0.3 s) that starts
#    no earlier than 0.4 s before a piece is placed at the start of the piece; in the teaser a word is also taken
#    if it starts up to 0.5 s before the piece and ends more than 0.2 s into it. Whisper puts the start of the first
#    word after a pause too early, into the silence, plan.py shortens that silence, and without this rule
#    the word fell out of the text.
#    Corrections with ^ or $ (they are for a single subtitle) are not applied here.
#      python text_out.py episode edl.json out/timemap.json episode-text.md [--track mp3]
#    --track - which file the episode time follows: video (default, pause for the title card card_sec) or mp3
#    (pause mp3_gap_sec). An audio-only episode needs --track mp3, otherwise times are off by card_sec - mp3_gap_sec.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, os, re

a = argparse.ArgumentParser()
sub = a.add_subparsers(dest="cmd", required=True)
s1 = sub.add_parser("source"); s1.add_argument("words"); s1.add_argument("out")
s1.add_argument("--words-offset", type=float, default=0.0)
s2 = sub.add_parser("episode"); s2.add_argument("edl"); s2.add_argument("timemap"); s2.add_argument("out")
s2.add_argument("--track", choices=["video", "mp3"], default="video")
o = a.parse_args()

if o.cmd == "source":
    W = json.load(open(os.path.expanduser(o.words)))
    hms = lambda t: f"{int(t)//3600}:{int(t)%3600//60:02d}:{t%60:05.2f}"
    lines = [f"[{hms(s['start'] + o.words_offset)} {s['start'] + o.words_offset:.2f}] {s['text'].strip()}" for s in W["segments"]]
else:
    E = json.load(open(o.edl)); TM = json.load(open(o.timemap))
    W = json.load(open(os.path.expanduser(E["words"]))); off = float(E.get("words_offset", 0))
    teaser, keep, main_off = TM["teaser"], TM["keep"], TM["main_offset_" + o.track]
    fixes = [f for f in E.get("fixes", []) if not (f[0].startswith("^") or f[0].endswith("$"))]

    def src2out(t, after_pause=False):
        x = main_off
        for s, e in keep:
            if s <= t < e - 0.1:
                return x + t - s
            if after_pause and s - 0.4 <= t < s:  # Whisper put the start of the word into the shortened pause
                return x
            x += e - s
        return None

    def fix(txt):
        for p, r in fixes:
            txt = re.sub(p, r, txt)
        return re.sub(r"\s+", " ", txt).strip()

    mmss = lambda t: f"{int(t)//60:02d}:{int(t)%60:02d}"
    lines, acc = [], 0
    for s, e in teaser:
        ws = [w for sg in W["segments"] for w in sg["words"]
              if s - 0.12 <= w["s"] + off < e or (s - 0.5 <= w["s"] + off < s and w["e"] + off > s + 0.2)]
        lines.append(f"[{mmss(acc)}] (teaser) " + fix("".join(w["w"] for w in ws)))
        acc += e - s
    allw = [w for sg in W["segments"] for w in sg["words"]]
    prev_end = {id(b): a["e"] for a, b in zip(allw, allw[1:])}
    pos = lambda w: src2out(w["s"] + off, after_pause=w["s"] - prev_end.get(id(w), -1e9) >= 0.3)
    for sg in W["segments"]:
        ws = [w for w in sg["words"] if pos(w) is not None]
        if ws:
            lines.append(f"[{mmss(pos(ws[0]))}] " + fix("".join(w["w"] for w in ws)))
open(o.out, "w").write("\n".join(lines) + "\n")
print(len(lines), "lines ->", o.out)
