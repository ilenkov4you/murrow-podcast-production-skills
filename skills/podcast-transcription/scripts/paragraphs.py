# Joins the segments of a raw transcript into paragraphs of about 40 seconds with a timestamp, so it is easy to read in full.
#   python3 paragraphs.py <raw.json> <out.txt> [--sec 40]
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import json, sys, argparse
a = argparse.ArgumentParser(); a.add_argument("src"); a.add_argument("out"); a.add_argument("--sec", type=float, default=40)
o = a.parse_args()
hms = lambda t: f"{int(t)//3600}:{int(t)%3600//60:02d}:{int(t)%60:02d}"
seg = json.load(open(o.src))["segments"]
out, cur, st = open(o.out, "w"), [], None
for s in seg:
    st = s["start"] if st is None else st
    cur.append(s["text"].strip())
    if s["end"] - st > o.sec:
        out.write(f"[{hms(st)}] " + " ".join(cur) + "\n"); cur, st = [], None
if cur:
    out.write(f"[{hms(st)}] " + " ".join(cur) + "\n")
print(len(seg), "segments,", sum(len(s["text"].split()) for s in seg), "words")
