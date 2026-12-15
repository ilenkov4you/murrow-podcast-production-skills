# Who speaks when, from Zoom's separate audio tracks ("Record a separate audio file for each participant": one file
# per participant, the same length as the shared recording). Every word of the episode transcript (words-final.json)
# gets a speaker by the loudness of the tracks in 20 ms frames and by which track has that word in its own Whisper
# transcript; speaker changes are smoothed with Viterbi (a change in the middle of a phrase is expensive, after a full
# stop cheap). Words are joined into turns, and a turn's timestamp is the start of its first word in the mp3.
# On a real episode this found a dozen short turns that text-only speaker guessing had given to the wrong person.
# Two speakers; working files go to <dir>/speakers/.
#
# 1. prepare - 16 kHz wav from the tracks, loudness by frames, Whisper on each whole track (about 15 minutes per hour
#    of recording per track on an M1; a step whose file exists is skipped, so an interrupted run can be repeated):
#      $PY speakers.py prepare <dir> --track Host=source/audio1.m4a --track Guest=source/audio2.m4a \
#          [--lang en] [--prompt-file prompt.txt]
#    Track time is source time, as in words-final.json (no -ss). --lang: default is the WHISPER_LANG environment
#    variable, then the "language" saved in words-final.json by trw.py.
# 2. assign - the speaker of every word and turn: speakers/replicas.json and speakers/review.txt
#    ("*" - a turn of up to 4 words, check it against the tracks). Manual corrections go into speakers/:
#      overrides.json - [[start, end (source seconds), "Name"], ...]: the speaker of words that start inside;
#      inserts.json - [[source seconds, "Name", "text"], ...]: a turn missing from the shared sound but present on a track.
#    The fixes from edl.json (except those with ^ or $) are applied to the text of the turns; speakers/fixcheck.txt lists
#    fixes that fired in the turns a different number of times than in the text by segments: fewer - a speaker change
#    split the fix; more - it caught a neighbouring phrase that landed in the same turn. Put such places in textfix.json.
#      $PY speakers.py assign <dir> [--edl edl.json]
# 3. render - transcript.md: speakers/head.md (header, "What the episode is about"), the turns, speakers/tail.md;
#    speakers/textfix.json - [[regex, replacement], ...] - corrections to the text of the turns (names, words by track).
#    The timestamp is found by the first six words of the turn in the word stream (within 30 s of the first word),
#    then moved to the start of the voice on the speaker's track if that is less than a second away. Prints turns
#    without a match and corrections that did not fire.
#      $PY speakers.py render <dir> <path to transcript.md>
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, re, shutil, subprocess, wave
import numpy as np


def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return "ffmpeg"


H = 0.02          # loudness frame, s
FFMPEG = ffmpeg_path()


def norm(w):
    return re.sub(r"[^\w%]", "", w.lower().replace("ё", "е"))  # Russian ё and е are the same letter


def mmss(v):
    v = int(v)
    return f"{v // 60:02d}:{v % 60:02d}"


def load_wav(p):
    w = wave.open(p)
    return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def jload(p, default=None):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def jdump(o, p, **kw):
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, **kw)


def paths(d):
    w = os.path.join(d, "speakers")
    os.makedirs(w, exist_ok=True)
    return w


# ---------- prepare ----------
def prepare(a):
    W = paths(a.dir)
    cfg = {"names": [], "wav": []}
    for i, t in enumerate(a.track):
        name, src = t.split("=", 1)
        src = src if os.path.isabs(src) else os.path.join(a.dir, src)
        wav = os.path.join(W, f"track{i}-16k.wav")
        if not os.path.exists(wav):
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
        cfg["names"].append(name)
        cfg["wav"].append(wav)
    if len(cfg["names"]) != 2:
        sys.exit("exactly two tracks are needed: --track Name=file twice")
    jdump(cfg, os.path.join(W, "speakers.json"), indent=1)
    fr = os.path.join(W, "frames.npz")
    if not os.path.exists(fr):
        res = {}
        n = int(16000 * H)
        for i, wav in enumerate(cfg["wav"]):
            x = load_wav(wav)
            m = len(x) // n
            rms = np.sqrt(np.mean(x[:m * n].reshape(m, n) ** 2, axis=1))
            res[f"t{i}"] = (20 * np.log10(rms + 1e-9)).astype(np.float32)
            print(cfg["names"][i], "frames", m, "share of digital silence", round(float(np.mean(rms == 0)), 3), flush=True)
        np.savez(fr, **res)
    prompt = open(a.prompt_file, encoding="utf-8").read().strip() if a.prompt_file else None
    lang = a.lang or (jload(os.path.join(a.dir, "words-final.json"), {}) or {}).get("language")
    whisper = None
    for i, wav in enumerate(cfg["wav"]):
        out = os.path.join(W, f"full{i}.json")
        if os.path.exists(out):
            continue
        if whisper is None:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from whisper_backend import Whisper
            whisper = Whisper(a.model)
        print(cfg["names"][i], "Whisper...", flush=True)
        o = whisper.transcribe(load_wav(wav), language=lang, prompt=prompt, words=True, condition=False)
        ws = [{"w": q["word"], "s": round(q["start"], 2), "e": round(q["end"], 2)} for s in o["segments"] for q in s["words"]]
        jdump(ws, out)
        print(cfg["names"][i], "words", len(ws), flush=True)


# ---------- shared by assign and render ----------
class Ep:
    def __init__(self, d):
        self.d, self.W = d, paths(d)
        self.cfg = jload(os.path.join(self.W, "speakers.json"))
        if not self.cfg:
            sys.exit("no speakers/speakers.json - run prepare first")
        self.names = self.cfg["names"]
        F = np.load(os.path.join(self.W, "frames.npz"))
        self.fr = [F["t0"], F["t1"]]
        self.tm = jload(os.path.join(d, "out", "timemap.json"))

    def place(self, s, e):
        """[('t'|'m', episode time)] by the middle of the word; the time is the word start, not before the piece start"""
        mid, res = (s + e) / 2, []
        off = 0.0
        for a, b in self.tm.get("teaser", []):
            if a <= mid < b:
                res.append(("t", off + max(s, a) - a))
            off += b - a
        off = self.tm["main_offset_mp3"]
        for a, b in self.tm["keep"]:
            if a <= mid < b:
                res.append(("m", off + max(s, a) - a))
            off += b - a
        return res

    def src2out(self, part, src):
        if part == "t":
            off, segs = 0.0, self.tm.get("teaser", [])
        else:
            off, segs = self.tm["main_offset_mp3"], self.tm["keep"]
        for a, b in segs:
            if a <= src < b:
                return off + src - a
            off += b - a
        return None

    def level(self, i, s, e):
        a, b = max(0, int((s - 0.04) / H)), int((e + 0.04) / H) + 1
        x = self.fr[i][a:b]
        return float(np.percentile(x, 90)) if len(x) else -99.0


# ---------- assign ----------
def viterbi(ws):
    if not ws:
        return []
    sc, bp = None, []
    for i, w in enumerate(ws):
        g = w["diff"] / 8.0 + w["ev"]
        em = (g, -g)
        if i == 0:
            sc = list(em)
            bp.append((None, None))
            continue
        gap = w["s"] - ws[i - 1]["e"]
        prev = ws[i - 1]["w"].strip()
        if prev and prev[-1] in ".?!…":
            P = 0.4            # a speaker change after the end of a sentence
        elif w["si"] != ws[i - 1]["si"] or gap > 0.35:
            P = 1.0            # a new Whisper segment or a pause
        else:
            P = 3.0            # in the middle of a phrase
        new, b = [0.0, 0.0], [0, 0]
        for k in (0, 1):
            stay, move = sc[k], sc[1 - k] - P
            new[k], b[k] = (stay, k) if stay >= move else (move, 1 - k)
            new[k] += em[k]
        sc = new
        bp.append(tuple(b))
    k = 0 if sc[0] >= sc[1] else 1
    out = [k]
    for i in range(len(ws) - 1, 0, -1):
        k = bp[i][k]
        out.append(k)
    return out[::-1]


def assign(a):
    E = Ep(a.dir)
    W = jload(os.path.join(a.dir, "words-final.json"))
    full = []
    for i in (0, 1):
        f = jload(os.path.join(E.W, f"full{i}.json"), [])
        full.append(sorted(f, key=lambda q: q["s"]))

    def near(i, word, s, e, tol=0.8):
        n = norm(word)
        if not n or not full[i]:
            return None
        for q in full[i]:
            if q["s"] > e + tol:
                break
            if q["e"] < s - tol:
                continue
            m = norm(q["w"])
            if m == n or (len(n) >= 5 and len(m) >= 5 and m[:5] == n[:5]):
                return True
        return False

    words = []
    for si, seg in enumerate(W["segments"]):
        for w in seg["words"]:
            pls = E.place(w["s"], w["e"])
            if not pls:
                continue
            e = max(w["e"], w["s"] + 0.1)
            diff = max(-40.0, min(40.0, E.level(0, w["s"], e) - E.level(1, w["s"], e)))
            n0, n1 = near(0, w["w"], w["s"], w["e"]), near(1, w["w"], w["s"], w["e"])
            ev = 3.0 if (n0 and not n1) else -3.0 if (n1 and not n0) else 0.0
            for part, t in pls:
                words.append(dict(si=si, w=w["w"], s=w["s"], e=w["e"], part=part, t=t, diff=round(diff, 1), ev=ev))
    for part in ("t", "m"):
        ws = [w for w in words if w["part"] == part]
        for w, k in zip(ws, viterbi(ws)):
            w["spk"] = k
    idx = {n: i for i, n in enumerate(E.names)}
    for s0, s1, name in jload(os.path.join(E.W, "overrides.json"), []):
        for w in words:
            if s0 <= w["s"] < s1:
                w["spk"] = idx[name]
    for t0, name, txt in jload(os.path.join(E.W, "inserts.json"), []):
        pos = next(i for i, w in enumerate(words) if w["part"] == "m" and w["s"] >= t0)
        words.insert(pos, dict(si=-1, w=" " + txt, s=t0, e=t0 + 0.5, part="m", t=E.src2out("m", t0), diff=0, ev=0, spk=idx[name]))
    jdump(words, os.path.join(E.W, "words-spk.json"))

    edl = jload(a.edl if os.path.isabs(a.edl) else os.path.join(a.dir, a.edl), {})
    fixes = [(p, r) for p, r in edl.get("fixes", []) if not (p.startswith("^") or p.endswith("$"))]

    def fix(t):
        for p, r in fixes:
            t = re.sub(p, r, t)
        return t

    reps = []
    for part in ("t", "m"):
        cur = None
        for w in [x for x in words if x["part"] == part]:
            if cur is None or w["spk"] != cur["spk"]:
                cur = dict(part=part, spk=w["spk"], ws=[])
                reps.append(cur)
            cur["ws"].append(w)
    out = []
    for r in reps:
        ws = r["ws"]
        raw = "".join(w["w"] for w in ws).strip()
        out.append(dict(part=r["part"], spk=r["spk"], t=ws[0]["t"], src=ws[0]["s"], n=len(ws), raw=raw, text=fix(raw)))
    jdump(out, os.path.join(E.W, "replicas.json"), indent=0)
    with open(os.path.join(E.W, "review.txt"), "w", encoding="utf-8") as f:
        for i, r in enumerate(out):
            flag = "*" if r["n"] <= 4 else " "
            f.write(f"{i:4d}{flag}{r['part']} {mmss(r['t'])} {r['src']:7.2f} {E.names[r['spk']]} n={r['n']:3d} | {r['text'][:160]}\n")
    segtxt = {}
    for w in words:
        segtxt.setdefault((w["part"], w["si"]), []).append(w["w"])
    segs = ["".join(v).strip() for v in segtxt.values()]
    with open(os.path.join(E.W, "fixcheck.txt"), "w", encoding="utf-8") as f:
        for p, r in fixes:
            n1, n2 = sum(len(re.findall(p, t)) for t in segs), sum(len(re.findall(p, x["raw"])) for x in out)
            if n2 != n1:      # fewer - a speaker change split the fix; more - it caught a neighbouring phrase
                f.write(f"{n1}->{n2} {p!r}\n")
    short = sum(1 for r in out if r["n"] <= 4)
    print("turns", len(out), "short (up to 4 words)", short, "- review.txt; fixes that fired differently in the turns - fixcheck.txt")


# ---------- render ----------
def cap(t):
    t, i = t.strip(), 0
    while i < len(t) and t[i] in "«\"(…–— ":
        i += 1
    return t[:i] + t[i].upper() + t[i + 1:] if i < len(t) else t


def endp(t):
    t = t.rstrip()
    if t.endswith(","):
        t = t[:-1] + ("." if len(t.split()) <= 3 else "…")
    elif t and t[-1] not in ".?!…»)" and t[-1].isalnum():
        t += "…"
    return t


def render(a):
    E = Ep(a.dir)
    reps = jload(os.path.join(E.W, "replicas.json"))
    words = jload(os.path.join(E.W, "words-spk.json"))
    tf = jload(os.path.join(E.W, "textfix.json"), [])
    head = open(os.path.join(E.W, "head.md"), encoding="utf-8").read()
    tailp = os.path.join(E.W, "tail.md")
    tail = open(tailp, encoding="utf-8").read() if os.path.exists(tailp) else ""

    stream = {"t": [], "m": []}      # (normalized word, episode time, source time, text)
    for w in words:
        st = stream[w["part"]]
        if st and not w["w"].startswith(" "):
            n, t, s, txt = st[-1]
            st[-1] = (norm(txt + w["w"]), t, s, txt + w["w"])      # a word Whisper split in two: "some" + "-thing"
        else:
            st.append((norm(w["w"]), w["t"], w["s"], w["w"]))

    def align(part, text, t0):
        q = [x for x in (norm(y) for y in text.split()) if x][:6]
        st, best = stream[part], None
        for i in range(len(st)):
            if abs(st[i][1] - t0) > 30:
                continue
            j, k, ok = i, 0, True
            while k < len(q):
                while j < len(st) and not st[j][0]:
                    j += 1
                if j >= len(st) or st[j][0] != q[k]:
                    ok = False
                    break
                j += 1
                k += 1
            if ok and (best is None or abs(st[i][1] - t0) < abs(best[1] - t0)):
                best = st[i]
        return best

    def onset(i, s):
        fr = E.fr[i]
        for j in range(int(max(0, s - 0.1) / H), min(len(fr), int((s + 1.0) / H) + 1)):
            if fr[j] > -40:
                return j * H
        return s

    unaligned, moved, cnt = [], 0, {}
    for i, r in enumerate(reps):
        txt = r["text"]
        for p, rep in tf:
            txt, n = re.subn(p, rep, txt)
            cnt[p] = cnt.get(p, 0) + n
        r["final"] = endp(cap(txt))
        hit = align(r["part"], r["final"], r["t"])
        if hit is None:
            t, s0 = r["t"], r["src"]
            unaligned.append(f"{mmss(t)} {E.names[r['spk']]}: {r['final'][:70]}")
        else:
            t, s0 = hit[1], hit[2]
        t2 = E.src2out(r["part"], max(onset(r["spk"], s0), s0))
        if t2 is not None and abs(t2 - t) < 1.0:
            moved += int(t2) != int(t)
            t = t2
        r["tc"] = mmss(t)

    out = [head.rstrip() + "\n", f"## {a.title}\n"]
    if any(r["part"] == "t" for r in reps):
        out.append(f"### {a.teaser}\n")
        out += [f"**{E.names[r['spk']]}** [{r['tc']}] {r['final']}\n" for r in reps if r["part"] == "t"]
        out.append(f"[{mmss(E.tm.get('teaser_len', 0))}] {a.music}\n")
        out.append(f"### {a.conversation}\n")
    out += [f"**{E.names[r['spk']]}** [{r['tc']}] {r['final']}\n" for r in reps if r["part"] == "m"]
    if tail.strip():
        out.append(tail.strip() + "\n")
    open(a.out, "w", encoding="utf-8").write("\n".join(out))
    open(os.path.join(E.W, "unaligned.txt"), "w", encoding="utf-8").write("\n".join(unaligned) + "\n")
    print("turns", len(reps), "without a match of the first six words", len(unaligned), "(speakers/unaligned.txt),",
          "moved to the voice start", moved)
    bad = [p for p, r in tf if cnt.get(p, 0) == 0]
    many = [(p, cnt[p]) for p, r in tf if cnt.get(p, 0) > 1]
    if bad:
        print("textfix.json corrections that did not fire:", bad)
    if many:
        print("textfix.json corrections that fired more than once:", many)


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("prepare"); p.add_argument("dir"); p.add_argument("--track", action="append", required=True); p.add_argument("--prompt-file")
p.add_argument("--lang", default=os.environ.get("WHISPER_LANG") or None); p.add_argument("--model", default=None)
p = sub.add_parser("assign"); p.add_argument("dir"); p.add_argument("--edl", default="edl.json")
p = sub.add_parser("render"); p.add_argument("dir"); p.add_argument("out")
for k, v in (("title", "Transcript"), ("teaser", "Teaser"), ("music", "Title music"), ("conversation", "Conversation")):
    p.add_argument(f"--{k}", default=v, help=f"heading or line in the transcript (default: {v})")
a = ap.parse_args()
a.dir = os.path.abspath(os.path.expanduser(a.dir))
{"prepare": prepare, "assign": assign, "render": render}[a.cmd](a)
