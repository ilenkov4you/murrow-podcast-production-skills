# Candidates for a tight edit: hesitation sounds without words between words ("uh", "mm" that Whisper did not
# write), filler words that Whisper did write, repeated words and words broken off with a hyphen. The script cuts
# nothing: Claude reads the list next to the transcript and copies the clear cases into the cuts of plan.json.
#   python fillers.py words.json interview-16k.wav <offset> [--words-offset N] [--plan plan.json] [--json cuts.json]
# Inputs as for gaps.py: words.json - output of trw.py (or words-final.json); interview-16k.wav - the 16 kHz mono wav
#   that was transcribed; offset - the source second where the wav starts; --words-offset - what to add to word times
#   to get source time (0 for words-final.json; by default equal to offset, as for trw.py output).
# --plan plan.json: only the part between its start and end, and nothing inside its cuts.
# Kinds:
#   sound   - a pause of --min-gap...--max-gap seconds between two words (longer ones are for gaps.py) with a steady
#             voiced sound of at least --min-voiced seconds inside: louder than the noise floor by --rel-db, periodic
#             (normalised autocorrelation in the 60-400 Hz pitch range above --min-periodicity), with a dip of
#             --dip-db below it on both sides (a sound joined to the word before or after is a misplaced boundary).
#             Breath and noise are not periodic, so they are left out. What looks the same is a piece of the word
#             next to the pause that Whisper left outside the word's timestamps (a final syllable after "t" or "k",
#             the end of a number): on a 58-minute test episode about a quarter of the sounds, mostly 0.2-0.3 s long,
#             none of 0.5 s or longer. Score = (periodicity + spectral steadiness + 2 x length) / 4, halved if a word
#             next to the pause is squeezed (over --max-rate syllables a second) or is a number written in digits.
#   filler  - a word Whisper wrote that is a hesitation: ru э, ээ, э-э, эм, м, мм, м-м, хм, а-а, ы; en uh, um, erm,
#             er, hmm, mm (regular expression --filler-re).
#   repeat  - the same word two or more times in a row with pauses of at most --repeat-gap seconds; all but the
#             last are cut. Score 0.9 without punctuation ("I I", "это это" - a stutter), 0.5 with a comma (often
#             said on purpose: "very, very small"), 0.4 for "да, да", "no, no", 0.35 for three or more, 0.3 across a
#             sentence end (often two people: "Hi! Hi"). Words joined by a hyphen ("чуть-чуть") are skipped.
#   broken  - a word broken off with a hyphen ("пр-", "th-"), higher score if the next word starts the same way.
# Output: a table sorted by time (source time, kind, seconds, score, three words before and after) and a summary by
#   kind; --json cuts.json - [{from, to, why, kind, score}] with score >= --min-score, in the format of the cuts in
#   plan.json (from = start of the first sound or word to cut, to = start of the first word to keep; plan.py moves
#   both to the quietest 20 ms nearby and ignores kind and score). For a sound, "to" is 0.2 s after its end or the
#   next word, whichever is first (0.3 s for a filler or broken-off word): the pause before it stays, the pause
#   after it goes, and a long pause after it is left to the pause shortening of plan.py.
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, json, re, wave
import numpy as np

FILLER_RE = (r"э+|э+(-э+)+|э+м+|м+|м+(-м+)+|хм+|а+(-а+)+|аа+|ы+|ы+(-ы+)+"
             r"|u+h+|u+m+|u+h+m+|e+r+m*|h+m+|m+(-m+)+|mm+")
SOFT_REPEAT = {"да", "нет", "ну", "так", "вот", "ага", "угу", "ок", "окей", "ладно", "хорошо", "привет", "спасибо",
               "yes", "no", "yeah", "yep", "ok", "okay", "so", "well", "right", "sure", "hi", "hello", "thanks"}
SR = 16000
WIN, HOP = 640, 160  # 40 ms window, 10 ms hop at 16 kHz


def norm(w):
    return re.sub(r"[^\w\-]", "", w.lower().replace("ё", "е")).strip()


def syllables(w):
    return len(re.findall(r"[аеёиоуыэюяaeiouy]", w.lower()))


def features(x):
    """Per 10 ms hop: level dB, periodicity (max of the normalised autocorrelation at a pitch peak, 60-400 Hz),
    band levels for spectral steadiness."""
    X = np.fft.rfft(x)
    X[np.fft.rfftfreq(len(x), 1 / SR) < 70] = 0  # rumble and DC would look periodic
    x = np.fft.irfft(X, len(x)).astype(np.float32)
    n = 1 + (len(x) - WIN) // HOP if len(x) >= WIN else 0
    if n <= 0:
        return None
    fr = x[np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]]
    fr = fr - fr.mean(1, keepdims=True)
    db = 10 * np.log10((fr ** 2).mean(1) + 1e-12)
    ac = np.fft.irfft(np.abs(np.fft.rfft(fr, 2 * WIN, axis=1)) ** 2, axis=1)[:, :WIN]
    c = np.cumsum(fr ** 2, axis=1)
    tau = np.arange(WIN)
    head = c[:, WIN - 1 - tau]
    tail = c[:, -1:] - np.concatenate([np.zeros((n, 1), np.float32), c[:, :-1]], 1)
    r = ac / np.sqrt(head * tail + 1e-12)
    lo, hi = SR // 400, SR // 60
    rr = r[:, lo - 1:hi + 2]
    peak = (rr[:, 1:-1] > rr[:, :-2]) & (rr[:, 1:-1] >= rr[:, 2:])  # a real pitch peak, not a slow decay
    per = np.where(peak, rr[:, 1:-1], 0).max(1)
    P = np.abs(np.fft.rfft(fr * np.hanning(WIN), axis=1)) ** 2
    f = np.fft.rfftfreq(WIN, 1 / SR)
    edges = np.geomspace(100, 6000, 21)
    bands = 10 * np.log10(np.stack([P[:, (f >= a) & (f < b)].sum(1) for a, b in zip(edges, edges[1:])], 1) + 1e-12)
    return db, per, bands


def runs(mask, hole=2):
    """Stretches of True, bridging holes of up to `hole` frames."""
    out, i, n = [], 0, len(mask)
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j = last = i
        while j < n and (mask[j] or j - last <= hole):
            if mask[j]:
                last = j
            j += 1
        out.append((i, last + 1))
        i = j
    return out


def main():
    a = argparse.ArgumentParser(description="Filler, hesitation and repeat candidates for cuts (see the header).")
    a.add_argument("words"); a.add_argument("audio"); a.add_argument("offset", type=float)
    a.add_argument("--words-offset", type=float, default=None)
    a.add_argument("--plan", help="plan.json: keep to its start-end and skip its cuts")
    a.add_argument("--json", help="write cut candidates with score >= --min-score here")
    a.add_argument("--min-score", type=float, default=0.6)
    a.add_argument("--kinds", default="sound,filler,repeat,broken", help="which kinds to look for")
    a.add_argument("--min-gap", type=float, default=0.25)
    a.add_argument("--max-gap", type=float, default=1.2)
    a.add_argument("--min-voiced", type=float, default=0.2, help="seconds of steady voiced sound in a pause")
    a.add_argument("--rel-db", type=float, default=12, help="dB above the noise floor for a voiced frame")
    a.add_argument("--min-periodicity", type=float, default=0.6)
    a.add_argument("--dip-db", type=float, default=6, help="dB of dip between the sound and the words around it")
    a.add_argument("--max-rate", type=float, default=12,
                   help="syllables per second above which a word next to a sound counts as squeezed by Whisper")
    a.add_argument("--repeat-gap", type=float, default=1.0)
    a.add_argument("--filler-re", default=FILLER_RE)
    a.add_argument("--debug", action="store_true", help="print the measurements of every sound")
    o = a.parse_args()
    kinds = set(o.kinds.split(","))
    woff = o.offset if o.words_offset is None else o.words_offset
    W = json.load(open(o.words, encoding="utf-8"))
    words = [(w["s"] + woff, w["e"] + woff, w["w"].strip(), w.get("p", 1.0)) for s in W["segments"] for w in s["words"]]
    start, end, done = -1e9, 1e9, []
    if o.plan:
        P = json.load(open(o.plan, encoding="utf-8"))
        start, end = P.get("start", start), P.get("end", end)
        done = [(c["from"], c["to"]) for c in P.get("cuts", [])]
    inside = lambda t0, t1: t0 >= start and t1 <= end and not any(a0 - 0.1 < t1 and t0 < b0 + 0.1 for a0, b0 in done)

    A = wave.open(o.audio)
    if A.getframerate() != SR or A.getnchannels() != 1 or A.getsampwidth() != 2:
        sys.exit(f"{o.audio}: need a 16 kHz mono 16-bit wav (ffmpeg -i <source> -ac 1 -ar 16000 <out>.wav)")
    N = A.getnframes()

    def read(t0, t1):
        i0, i1 = max(0, int((t0 - o.offset) * SR)), min(N, int((t1 - o.offset) * SR))
        if i1 <= i0:
            return np.zeros(0, np.float32)
        A.setpos(i0)
        return np.frombuffer(A.readframes(i1 - i0), dtype=np.int16).astype(np.float32) / 32768

    # noise floor: 10th percentile of 20 ms levels over the analysed part, read in one-minute blocks
    lv, t, H = [], max(o.offset, start), int(SR * 0.02)
    while t < min(o.offset + N / SR, end):
        x = read(t, min(t + 60, end))
        m = len(x) // H
        if m:
            lv.append(20 * np.log10(np.sqrt((x[:m * H].reshape(m, H) ** 2).mean(1)) + 1e-9))
        t += 60
    lv = np.concatenate(lv) if lv else np.array([-90.0])
    floor = float(np.percentile(lv, 10))
    print(f"noise floor (10th percentile) {floor:.1f} dB, speech (median) {np.median(lv):.1f} dB, "
          f"voiced sound above {floor + o.rel_db:.1f} dB")

    sp = [w for w in words if norm(w[2]).strip("-")]  # without "–", "%" and the like
    found = []  # (from, to, kind, seconds, score, first cut word, first kept word (indices in sp), note)
    fre = re.compile(rf"^(?:{o.filler_re})$")

    if "sound" in kinds:
        M = 0.15  # look this far into the words on each side to see whether the sound is joined to them
        for k in range(len(sp) - 1):
            e1, s2 = sp[k][1], sp[k + 1][0]
            if not (o.min_gap <= s2 - e1 <= o.max_gap) or not inside(e1, s2):
                continue
            t0 = max(e1 - M, o.offset)  # the wav may start inside the word before
            F = features(read(t0, s2 + M))
            if F is None:
                continue
            db, per, bands = F
            tc = t0 + (WIN / 2 + HOP * np.arange(len(db))) / SR  # frame centres
            voiced = (db > floor + o.rel_db) & (per > o.min_periodicity)
            for r0, r1 in runs(voiced):
                a0, b0 = tc[r0] - HOP / SR / 2, tc[r1 - 1] + HOP / SR / 2
                dur = b0 - a0
                if dur < o.min_voiced or a0 < e1 - 0.05 or b0 > s2 + 0.05:
                    continue  # too short, or it runs into the word before or after: a misplaced word boundary
                lvl = float(np.median(db[r0:r1]))
                dipL = lvl - float(db[:r0].min()) if r0 else 0.0
                dipR = lvl - float(db[r1:].min()) if r1 < len(db) else 0.0
                if min(dipL, dipR) < o.dip_db:
                    continue
                seg = bands[r0:r1]
                mu = np.median(seg, 0)
                steady = float(np.mean([np.corrcoef(v, mu)[0, 1] for v in seg]))
                p = float(np.median(per[r0:r1]))
                # length counts twice: on the test episode no sound of 0.5 s or longer was a word, while most
                # pieces of words were 0.2-0.3 s
                score = float(np.clip((p - 0.6) / 0.35, 0, 1) + np.clip((steady - 0.7) / 0.25, 0, 1)
                              + 2 * np.clip((dur - 0.2) / 0.3, 0, 1)) / 4
                note = f"level {lvl:.0f} dB, periodicity {p:.2f}, steadiness {steady:.2f}, dips {dipL:.0f}/{dipR:.0f} dB"
                fast = [w[2] for w in (sp[k], sp[k + 1]) if re.search(r"\d", w[2]) or syllables(w[2]) >= 2
                        and syllables(w[2]) / max(w[1] - w[0], 0.01) > o.max_rate]
                if fast:  # a squeezed word or a number next to the pause: the "sound" is most likely a part of it
                    score *= 0.5
                    note += f", unreliable word boundary: {' '.join(fast)}"
                found.append((round(a0, 2), round(min(s2, b0 + 0.2), 2), "sound", dur, score, k + 1, k + 1, note))

    for k in range(len(sp) - 1):
        (s1, e1, t1, p1), (s2, e2, t2, p2) = sp[k], sp[k + 1]
        w, v = norm(t1), norm(t2)
        if not inside(s1, e1) or w.startswith("-"):
            continue  # "-то", "-м": the end of the word before, split off by Whisper
        if "filler" in kinds and fre.match(w):
            found.append((s1, min(s2, e1 + 0.3), "filler", e1 - s1, 0.9, k, k + 1, f"Whisper wrote «{t1}», probability {p1:.2f}"))
            continue
        if "broken" in kinds and t1.rstrip(",.").endswith(("-", "—")) and len(w.strip("-")) <= 6:
            score = 0.9 if v.startswith(w.strip("-")) else 0.6
            found.append((s1, min(s2, e1 + 0.3), "broken", e1 - s1, score, k, k + 1, f"«{t1} {t2}»"))

    k = 0
    while "repeat" in kinds and k < len(sp) - 1:  # a chain of the same word: everything but the last one is cut
        m = k
        while (m + 1 < len(sp) and norm(sp[m][2]) == norm(sp[m + 1][2]) and sp[m + 1][0] - sp[m][1] <= o.repeat_gap
               and not norm(sp[k][2]).startswith("-") and not sp[m][2].endswith("-")):
            m += 1
        if m == k or not inside(sp[k][0], sp[m][0]):
            k = m + 1
            continue
        between = [w[2] for w in sp[k:m]]
        score = 0.9  # "я я", "это это": a stutter, Whisper writes it without punctuation
        if any(t.endswith(",") for t in between):
            score = 0.5  # "откладывали, откладывали" - often said on purpose: below the default --min-score
        if norm(sp[k][2]) in SOFT_REPEAT:
            score = 0.4  # "да, да", "no, no"
        if m - k >= 2:
            score = min(score, 0.35)  # three or more in a row - emphasis
        if any(re.search(r"[.?!…]$", t) for t in between):
            score = 0.3  # across a sentence end - often two people ("Привет! Привет")
        found.append((sp[k][0], sp[m][0], "repeat", sp[m][0] - sp[k][0], score, k, m, " ".join(between + [sp[m][2]])))
        k = m + 1

    # overlapping sounds become one cut
    found.sort()
    merged = []
    for f in found:
        m = merged[-1] if merged else None
        if m and m[2] == f[2] == "sound" and f[0] <= m[1] + 0.01:
            merged[-1] = (m[0], max(m[1], f[1]), m[2], m[3] + f[3], max(m[4], f[4]), m[5], f[6], m[7] + "; " + f[7])
        else:
            merged.append(f)

    text = lambda a0, b0: " ".join(w[2] for w in sp[max(0, a0):max(0, b0)])
    hms = lambda t: f"{int(t) // 3600}:{int(t) % 3600 // 60:02d}:{t % 60:05.2f}"
    why = {"sound": "hesitation sound without words", "filler": "filler word",
           "repeat": "repeated word, all but the last cut", "broken": "broken-off word"}
    out = []
    for a0, b0, kind, dur, score, kb, ke, note in merged:
        what = "[sound]" if kind == "sound" else f"[{text(kb, ke)}]"
        c = f"...{text(kb - 3, kb)} {what} {text(ke, ke + 3)}..."
        print(f"{a0:8.2f} {hms(a0)} {kind:6} {dur:4.2f} s score {score:.2f} | {c}" + (f" | {note}" if o.debug else ""))
        if score >= o.min_score:
            out.append({"from": round(a0, 2), "to": round(b0, 2), "why": f"{why[kind]} {dur:.1f} s: {c} (fillers.py)",
                        "kind": kind, "score": round(score, 2)})
    counts = {k: sum(1 for f in merged if f[2] == k) for k in ("sound", "filler", "repeat", "broken")}
    sure = {k: sum(1 for f in merged if f[2] == k and f[4] >= o.min_score) for k in counts}
    print("candidates: " + ", ".join(f"{k} {counts[k]} ({sure[k]} with score >= {o.min_score:g})" for k in counts if k in kinds))
    if o.json:
        json.dump(out, open(o.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{len(out)} cuts -> {o.json} (candidates: check each against the transcript before copying into plan.json)")


if __name__ == "__main__":
    main()
