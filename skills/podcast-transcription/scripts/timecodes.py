# Refines the timestamps of lines in a formatted transcript against the raw Whisper transcript.
# A line looks like "**Name** [0:12:34] text". For each line the script looks within +-2 minutes for the place where
# the raw text is most similar to the start of the line and sets the timestamp there.
# Short lines ("Yes", "No") match weakly; their timestamps stay as they were, and the script lists them.
#   python3 timecodes.py <raw.json> <formatted.md>
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, sys, re, difflib, unicodedata


def norm(s):
    """Lowercase, accents and diacritics removed (so spelling variants of a letter match), only letters, digits and spaces."""
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^\w ]|_", "", s)


if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
    sys.exit("usage: python3 timecodes.py <raw.json> <formatted.md>")
seg = json.load(open(sys.argv[1]))["segments"]
words = []
for s in seg:
    ws = norm(s["text"]).split()
    for i, w in enumerate(ws):
        words.append((s["start"] + (s["end"] - s["start"]) * i / max(len(ws), 1), w))
hms = lambda t: f"{int(t)//3600}:{int(t)%3600//60:02d}:{int(t)%60:02d}"
sec = lambda ts: sum(int(x) * k for x, k in zip(ts.split(":"), (3600, 60, 1)))
weak = []
def fix(m):
    who, ts, rest = m.groups()
    t, q = sec(ts), " ".join(norm(rest).split()[:6])
    best = (0, t)
    for i, (wt, _) in enumerate(words):
        if abs(wt - t) <= 120:
            r = difflib.SequenceMatcher(None, q, " ".join(w for _, w in words[i:i + 6])).ratio()
            if r > best[0]:
                best = (r, wt)
    if best[0] < 0.5:
        weak.append(ts); return m.group(0)
    return f"**{who}** [{hms(best[1])}]{rest}"
p = sys.argv[2]
txt, n = re.subn(r"\*\*([^*\n]+)\*\* \[(\d+:\d\d:\d\d)\](.*)", fix, open(p).read())
open(p, "w").write(txt)
print(f"lines: {n}, left as they were (weak match): {', '.join(weak) or 'none'}")
