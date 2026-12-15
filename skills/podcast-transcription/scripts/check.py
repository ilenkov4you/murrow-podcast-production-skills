# Checks raw Whisper transcripts for typical failures without reading them in full: loops (one phrase 8 times in a row
# or 5 times over more than 10 seconds), gaps between segments, letters outside the expected script, too few words
# per minute and hallucinated phrases ("Thanks for watching", "Subtitles by ...") that Whisper writes over silence.
# A loop in the last 2 minutes is a tail after the speech ends and does not hurt the text. For other places the script
# looks at the audio: silence under the place means no speech was lost; sound means the place is worth listening to.
# A hallucinated phrase over sound is not shown: in live streams people really do say "subscribe".
#   python3 check.py [name ...] [--context] [--lang en] [--phrases file.txt]
# Without names checks every transcript in raw/. A name can contain an asterisk: '2024-*-show-*'.
# --context prints three segments before and after every place.
# --lang: the expected language; by default the "language" that tr.py saved in the transcript.
# --phrases: extra regular expressions, one per line, for phrases Whisper hallucinates in your language
#   (the built-in list is English only).
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, re, sys, glob, os, argparse, shutil, subprocess
if os.environ.get("PODCAST_CACHE"):  # the same rule as common.sh
    CACHE = os.environ["PODCAST_CACHE"]
elif sys.platform == "darwin":
    CACHE = os.path.expanduser("~/Library/Caches/podcast-transcription")
else:
    CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "podcast-transcription")


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return None


FFMPEG = ffmpeg_path()
HALL_EN = [r"thanks? (?:you )?for watching", r"subtitles? (?:by|made by|created by)", r"please subscribe",
           r"subscribe to (?:my|the|our) channel", r"to be continued"]
# letter ranges: Latin (with Latin-1, Latin Extended A/B and Latin Extended Additional) and Cyrillic
LATIN = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ]")
CYR = re.compile(r"[Ѐ-ӿ]")
CYRILLIC_LANGS = {"ru", "uk", "be", "bg", "mk", "kk", "ky", "tg", "mn"}
LATIN_LANGS = {"en", "de", "fr", "es", "it", "pt", "nl", "pl", "cs", "sk", "sv", "no", "nb", "nn", "da", "fi", "tr", "ro",
               "hu", "hr", "sl", "bs", "lt", "lv", "et", "eo", "ca", "gl", "eu", "ga", "cy", "is", "id", "ms", "vi", "sw",
               "af", "tl", "sq", "mt", "az", "uz"}
a = argparse.ArgumentParser(); a.add_argument("names", nargs="*"); a.add_argument("--context", action="store_true")
a.add_argument("--lang", default=None); a.add_argument("--phrases", default=None)
o = a.parse_args()
extra = [ln.strip() for ln in open(o.phrases, encoding="utf-8")] if o.phrases else []
HALL = re.compile("|".join(HALL_EN + [x for x in extra if x and not x.startswith("#")]), re.I)
files = sorted({f for n in (o.names or ["*"]) for f in glob.glob(f"{CACHE}/raw/{n}.json")})
if not files:
    sys.exit("no transcripts with these names in " + CACHE + "/raw")
mmss = lambda t: f"{int(t)//60}:{int(t)%60:02d}"

def silence(name, start, end):
    """Share of silence (below -50 dB) in a stretch of audio; None if the audio has been deleted."""
    mp3 = f"{CACHE}/audio/{name}.mp3"
    if not os.path.exists(mp3) or not FFMPEG:
        return None
    d = max(end - start, 1)
    r = subprocess.run([FFMPEG, "-ss", str(start), "-t", str(d), "-i", mp3, "-af", "silencedetect=noise=-50dB:d=0.5", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    total = sum(float(x) for x in re.findall(r"silence_duration: ([\d.]+)", r))
    starts = re.findall(r"silence_start: (-?[\d.]+)", r)
    if len(starts) > len(re.findall(r"silence_end", r)):  # silence lasts until the end of the stretch
        total += d - float(starts[-1])
    return min(total / d, 1)

def verdict(share):
    if share is None: return "audio deleted - check by meaning"
    if share >= 0.8: return "silence under it, no speech lost"
    if share <= 0.2: return "sound under it - speech may be lost, listen"
    return f"silence {share:.0%} of the stretch, the rest is sound - speech may be partly lost"

total_min = total_words = flagged = 0
for f in files:
    name = os.path.basename(f)[:-5]
    data = json.load(open(f))
    seg = data["segments"]
    if not seg:
        print(f"{name}: empty transcript"); flagged += 1; continue
    dur = seg[-1]["end"]; words = sum(len(s["text"].split()) for s in seg)
    total_min += dur / 60; total_words += words
    issues, in_loop = [], set()  # issues: (text, segment index for context)
    i = 0
    while i < len(seg):
        j = i
        while j + 1 < len(seg) and seg[i]["text"].strip() and seg[j + 1]["text"].strip() == seg[i]["text"].strip():
            j += 1
        s, e, n = seg[i]["start"], seg[j]["end"], j - i + 1
        if n >= 8 or (n >= 5 and e - s >= 10):
            in_loop.update(range(i, j + 1))
            where = "tail after the speech ends" if s > dur - 120 else verdict(silence(name, s, e))
            issues.append((f"repeat x{n} {mmss(s)}-{mmss(e)} \"{seg[i]['text'].strip()[:40]}\": {where}", i))
        i = j + 1
    for k in range(1, len(seg)):
        s, e = seg[k - 1]["end"], seg[k]["start"]
        if e - s > 60:
            issues.append((f"gap {mmss(s)}-{mmss(e)}: {verdict(silence(name, s, e))}", k))
    txt = " ".join(s["text"] for s in seg)
    lang = o.lang or data.get("language")
    lat, cyr = len(LATIN.findall(txt)), len(CYR.findall(txt))
    if lang in CYRILLIC_LANGS or lang in LATIN_LANGS:
        foreign = (lat if lang in CYRILLIC_LANGS else cyr) / max(1, lat + cyr)
        if foreign > 0.15:
            issues.append((f"{foreign:.0%} of letters are in the wrong script for '{lang}' - wrong --lang?", None))
    if words / (dur / 60) < 60:
        issues.append((f"few words: {words / (dur / 60):.0f} per minute", None))
    for k, s in enumerate(seg):
        if k in in_loop or s["start"] > dur - 120 or not HALL.search(s["text"]):
            continue
        share = silence(name, s["start"], s["end"])
        if share is None or share >= 0.8:
            issues.append((f"\"{s['text'].strip()[:40]}\" at {mmss(s['start'])}: "
                           + ("hallucination over silence, remove when formatting" if share is not None else verdict(share)), k))
    print(f"{name}: {dur / 60:.0f} min, {words} words" + ("" if issues else ", no remarks"))
    flagged += bool(issues)
    for text, k in issues:
        print("  - " + text)
        if o.context and k is not None:
            for s in seg[max(0, k - 3):k + 4]:
                print(f"      {mmss(s['start'])} {s['text'].strip()[:100]}")
print(f"total {len(files)} transcripts, {total_min:.0f} min, {total_words} words; with remarks - {flagged}")
