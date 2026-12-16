#!/usr/bin/env python3
"""Check a podcast episode in the show's RSS feed against the mp3 on disk - before and after the release.

Before the upload (--before): reads the feed and names the next episode number in release order; with --number
it compares the planned number with that and fails if they differ; with --title it fails if an episode with the
same title is already in the feed; with --mp3 it prints the size and length of the file for the provider's upload form.

  python3 feed_check.py https://example.com/feed.xml --before --number 7 --title "Jane Example" --mp3 ep07.mp3

After the upload (pick the episode with --number, --title, --guid or --latest):

  python3 feed_check.py https://example.com/feed.xml --title "Jane Example" --mp3 ep07.mp3 --number 7
  python3 feed_check.py feed.xml --latest --json check.json        # a local copy of the feed, no network

Checks: the episode is in the feed; <enclosure length> equals the size of the mp3 in bytes; <itunes:duration>
matches the length of the mp3 within --tolerance seconds (the length is measured with ffmpeg: the FFMPEG environment
variable, the ffmpeg of ~/.local/whisper-env, ffmpeg in PATH; without ffmpeg the length check is skipped and said
so); <itunes:episode> is the expected number, is not used twice in the season and follows the previous episode;
every --link is in the episode description. Trailers and bonus episodes (<itunes:episodeType>) are not counted
in the numbering.

--host-reencodes: the hosting provider re-encodes uploads (the file in the feed is not your file), so a size difference is
reported as a note instead of an error and the length is what counts.

Only reads: no uploads, no changes. Exit code 0 - no errors (warnings may be printed), 1 - an error or the feed
could not be read, 2 - wrong arguments. Requests go out with a plain User-Agent without personal data.
Python 3.10+, standard library only.
"""
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, gzip, html, json, re, shutil, subprocess, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

USER_AGENT = "Mozilla/5.0 (compatible; podcast-release/1.0)"
NS = {"itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
      "content": "http://purl.org/rss/1.0/modules/content/"}


# ---------- feed ----------

def read_source(src, timeout=30):
    """Bytes of a feed: a local file path, a file:// address or an http(s) address."""
    if src.startswith("file://"):
        src = src[7:]
    if not re.match(r"^https?://", src):
        with open(os.path.expanduser(src), "rb") as f:
            data = f.read()
    else:
        req = urllib.request.Request(src, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
    if data[:2] == b"\x1f\x8b":  # some servers send gzip without saying so
        data = gzip.decompress(data)
    return data


def parse_int(s):
    s = (s or "").strip()
    return int(s) if s.isdigit() else None


def parse_duration(s):
    """<itunes:duration> in seconds: "1822", "1822.4", "30:22" or "0:30:22"; None if it can't be read."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        if ":" in s:
            sec = 0.0
            for part in s.split(":"):
                sec = sec * 60 + float(part)
            return sec
        return float(s)
    except ValueError:
        return None


def parse_feed(data):
    """The channel title and the items of an RSS feed, in feed order."""
    root = ET.fromstring(data.lstrip())
    ch = root.find("channel")
    if ch is None:
        raise ValueError("no <channel> in the feed: is this an RSS feed?")
    items = []
    for i, it in enumerate(ch.findall("item")):
        enc = it.find("enclosure")
        pub = it.findtext("pubDate")
        try:
            dt = parsedate_to_datetime(pub) if pub else None
        except (TypeError, ValueError):
            dt = None
        desc = " ".join(x for x in (it.findtext("description"), it.findtext("content:encoded", namespaces=NS),
                                    it.findtext("itunes:summary", namespaces=NS)) if x)
        items.append({
            "index": i,
            "title": (it.findtext("title") or "").strip(),
            "guid": (it.findtext("guid") or "").strip(),
            "link": (it.findtext("link") or "").strip(),
            "pubDate": pub,
            "dt": dt,
            "type": ((it.findtext("itunes:episodeType", namespaces=NS) or "full").strip().lower()),
            "number": parse_int(it.findtext("itunes:episode", namespaces=NS)),
            "season": parse_int(it.findtext("itunes:season", namespaces=NS)),
            "duration_raw": it.findtext("itunes:duration", namespaces=NS),
            "duration": parse_duration(it.findtext("itunes:duration", namespaces=NS)),
            "enclosure_url": enc.get("url") if enc is not None else None,
            "enclosure_type": enc.get("type") if enc is not None else None,
            "length": parse_int(enc.get("length")) if enc is not None else None,
            "description": html.unescape(desc),
        })
    return {"title": (ch.findtext("title") or "").strip(), "items": items}


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().casefold()


def regular(items):
    """Regular episodes (not trailers or bonus episodes), oldest first: by pubDate, or reversed feed order."""
    reg = [x for x in items if x["type"] not in ("trailer", "bonus")]
    if reg and all(x["dt"] for x in reg):
        return sorted(reg, key=lambda x: (x["dt"].timestamp(), -x["index"]))
    return sorted(reg, key=lambda x: -x["index"])  # feeds list the newest first


def select(items, number=None, title=None, guid=None, latest=False, season=None):
    """(episode, problem): the episode picked by guid, part of the title, number or --latest."""
    if guid:
        hit = [x for x in items if x["guid"] == guid]
        return (hit[0], None) if hit else (None, f"no episode with guid {guid}")
    if title:
        exact = [x for x in items if norm(x["title"]) == norm(title)]
        hit = exact or [x for x in items if norm(title) in norm(x["title"])]
        if len(hit) > 1:
            return None, "the title matches several episodes: " + "; ".join(f'"{x["title"]}"' for x in hit[:5])
        return (hit[0], None) if hit else (None, f'no episode with "{title}" in the title')
    reg = regular(items)
    if number is not None:
        hit = [x for x in reg if x["number"] == number and (season is None or x["season"] == season)]
        if len(hit) > 1:
            return None, f"number {number} is in several seasons: pass --season"
        if hit:
            return hit[0], None
        if not any(x["number"] for x in reg):
            return None, "the feed has no <itunes:episode> numbers: pick the episode with --title or --guid"
        return None, f"no episode number {number}"
    if latest:
        return (reg[-1], None) if reg else (None, "the feed has no regular episodes")
    return None, "pick the episode: --number, --title, --guid or --latest"


def numbering(items, season=None, auto=True):
    """Numbers of regular episodes in a season: the season, the episodes in it, next by number and by count.
    With auto and no season, the season of the newest regular episode."""
    reg = regular(items)
    if auto and season is None and reg:
        season = reg[-1]["season"]
    eps = [x for x in reg if x["season"] == season]
    nums = [x["number"] for x in eps if x["number"] is not None]
    dup = sorted({n for n in nums if nums.count(n) > 1})
    gaps = sorted(set(range(min(nums), max(nums) + 1)) - set(nums)) if nums else []
    return {"season": season, "episodes": eps, "count": len(eps), "numbered": len(nums),
            "next_by_number": (max(nums) + 1) if nums else None, "next_by_count": len(eps) + 1,
            "duplicates": dup, "gaps": gaps}


# ---------- the file on disk ----------

def ffmpeg_path():
    """FFMPEG environment variable, then the ffmpeg installed by setup.sh, then ffmpeg in PATH."""
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return None


def media_length(path):
    """(seconds, note) of an audio file by ffmpeg's header reading; (None, reason) without ffmpeg."""
    ff = ffmpeg_path()
    if not ff:
        return None, "ffmpeg not found (FFMPEG, ~/.local/whisper-env, PATH)"
    r = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True, errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if not m:
        return None, "ffmpeg did not report a length"
    sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    note = "estimated from the bitrate" if "Estimating duration from bitrate" in r.stderr else ""
    return sec, note


def hms(sec):
    if sec is None:
        return "-"
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


# ---------- report ----------

class Report:
    def __init__(self):
        self.lines, self.errors, self.warnings = [], 0, 0

    def add(self, kind, text):
        if kind == "ERROR":
            self.errors += 1
        elif kind == "WARN":
            self.warnings += 1
        self.lines.append({"kind": kind, "text": text})
        print(f"{kind:<5} {text}")


def check_before(feed, a, rep):
    reg = regular(feed["items"])
    other = len(feed["items"]) - len(reg)
    rep.add("INFO", f'show "{feed["title"]}": {len(reg)} regular episodes'
                    + (f", {other} trailers or bonus episodes (not counted)" if other else ""))
    n = numbering(feed["items"], a.season)
    s = f"season {n['season']}, " if n["season"] is not None else ""
    if n["numbered"]:
        nxt = n["next_by_number"]
        rep.add("INFO", f"{s}next episode number from <itunes:episode>: {nxt} (counting episodes: {n['next_by_count']})")
        if n["duplicates"]:
            rep.add("WARN", f"numbers used twice in the feed: {n['duplicates']}")
        if n["gaps"]:
            rep.add("WARN", f"numbers missing in the feed: {n['gaps'][:20]}")
        if n["numbered"] < n["count"]:
            rep.add("WARN", f"{n['count'] - n['numbered']} regular episodes have no <itunes:episode>")
    else:
        nxt = n["next_by_count"]
        rep.add("INFO", f"{s}the feed has no <itunes:episode> numbers; next number, counting regular episodes: {nxt}")
    if a.number is not None:
        if a.number == nxt:
            rep.add("OK", f"planned number {a.number} is next in the feed")
        else:
            rep.add("ERROR", f"planned number {a.number}, but the feed says the next is {nxt}: "
                             "settle the number with the host before the upload")
    if a.title:
        same = [x for x in feed["items"] if norm(x["title"]) == norm(a.title)]
        part = [x for x in feed["items"] if norm(a.title) in norm(x["title"]) and x not in same]
        if same:
            rep.add("ERROR", f'an episode with this title is already in the feed ({same[0]["pubDate"]}): '
                             "is this a second upload?")
        for x in part[:3]:
            rep.add("NOTE", f'"{a.title}" is part of an existing title: "{x["title"]}" ({x["pubDate"]})')
    if a.mp3:
        size = os.path.getsize(a.mp3)
        sec, note = media_length(a.mp3)
        rep.add("INFO", f"file {os.path.basename(a.mp3)}: {size} bytes, length {hms(sec)}"
                        + (f" ({note})" if note else ""))


def check_after(feed, a, rep):
    ep, problem = select(feed["items"], a.number, a.title, a.guid, a.latest, a.season)
    if not ep:
        rep.add("ERROR", f"episode not found: {problem}")
        latest = regular(feed["items"])[-3:]
        if latest:
            rep.add("INFO", "latest in the feed: " + "; ".join(f'"{x["title"]}" ({x["pubDate"]})' for x in reversed(latest)))
        return None
    rep.add("OK", f'in the feed: "{ep["title"]}"')
    rep.add("INFO", f'guid {ep["guid"] or "-"}, published {ep["pubDate"] or "-"}, type {ep["type"]}, '
                    f'file {ep["enclosure_url"] or "-"}')
    if ep["enclosure_url"] is None:
        rep.add("ERROR", "the episode has no <enclosure>: there is no audio in the feed")
    elif ep["enclosure_type"] and not ep["enclosure_type"].startswith("audio/"):
        rep.add("WARN", f'enclosure type is {ep["enclosure_type"]}, not audio/*')

    # size and length against the file
    if a.mp3:
        size = os.path.getsize(a.mp3)
        if ep["length"] in (None, 0):
            rep.add("WARN", f"the feed gives no file size (<enclosure length>); the file is {size} bytes")
        elif ep["length"] == size:
            rep.add("OK", f"size {size} bytes in the feed = the file")
        elif a.host_reencodes:
            rep.add("NOTE", f'size {ep["length"]} bytes in the feed, the file {size}: the host re-encodes, '
                            "the length decides")
        else:
            rep.add("ERROR", f'size {ep["length"]} bytes in the feed, the file {size}: another file was uploaded '
                             "(an earlier build?) or the host re-encodes (then --host-reencodes)")
        sec, note = media_length(a.mp3)
        if sec is None:
            rep.add("SKIP", f"length not compared: {note}")
        elif ep["duration"] is None:
            rep.add("WARN", f"the feed gives no <itunes:duration>; the file is {hms(sec)}")
        elif abs(ep["duration"] - sec) <= a.tolerance:
            rep.add("OK", f'length {hms(ep["duration"])} in the feed = the file {hms(sec)}'
                          + (f" ({note})" if note else ""))
        else:
            rep.add("ERROR", f'length {hms(ep["duration"])} ({ep["duration_raw"]}) in the feed, the file {hms(sec)}'
                             + (f" ({note})" if note else ""))
    else:
        rep.add("SKIP", "no --mp3: size and length not compared with the file")

    # number
    if ep["type"] in ("trailer", "bonus"):
        rep.add("NOTE", f'a {ep["type"]} episode: not counted in the numbering')
    else:
        n = numbering(feed["items"], ep["season"], auto=False)
        eps = n["episodes"]
        if ep["number"] is None:
            if n["numbered"]:
                rep.add("ERROR", "the episode has no <itunes:episode>, while other episodes are numbered")
            else:
                rep.add("NOTE", "the feed has no <itunes:episode> numbers")
                pos = eps.index(ep) + 1
                if a.number is not None and a.number != pos:
                    rep.add("ERROR", f"expected number {a.number}, but counting regular episodes, the episode is number {pos}")
                else:
                    rep.add("INFO", f"counting regular episodes, it is number {pos}")
        else:
            if a.number is not None and ep["number"] != a.number:
                rep.add("ERROR", f'<itunes:episode> is {ep["number"]}, expected {a.number}')
            elif a.number is not None:
                rep.add("OK", f"number {a.number}")
            twins = [x for x in eps if x["number"] == ep["number"] and x is not ep]
            if twins:
                rep.add("ERROR", f'number {ep["number"]} is also used by "{twins[0]["title"]}"')
            i = eps.index(ep)
            prev = next((x for x in reversed(eps[:i]) if x["number"] is not None), None)
            if prev and prev["number"] + 1 != ep["number"]:
                rep.add("ERROR", f'number {ep["number"]} does not follow the previous episode, number {prev["number"]} '
                                 f'("{prev["title"]}")')
            elif prev:
                rep.add("OK", f'number {ep["number"]} follows {prev["number"]}')

    # links in the description
    for link in a.link or []:
        if link in ep["description"]:
            rep.add("OK", f"link in the description: {link}")
        else:
            rep.add("ERROR", f"link not in the description: {link}")
    return ep


def main():
    for stream in (sys.stdout, sys.stderr):  # Cyrillic titles and questions on Windows, where a pipe is cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("feed", help="feed URL (https://...) or a path to a local copy of the feed")
    ap.add_argument("--before", action="store_true", help="before the upload: next number, duplicates, file info")
    ap.add_argument("--number", type=int, help="episode number (before: the planned one; after: picks the episode)")
    ap.add_argument("--title", help="part of the episode title (before: checks it is not in the feed yet)")
    ap.add_argument("--guid", help="the episode's <guid>")
    ap.add_argument("--latest", action="store_true", help="the newest regular episode")
    ap.add_argument("--season", type=int, help="season, if the feed numbers episodes by season")
    ap.add_argument("--mp3", help="the final mp3 on disk")
    ap.add_argument("--tolerance", type=float, default=2.0, help="allowed length difference, seconds (default 2)")
    ap.add_argument("--host-reencodes", action="store_true", help="a size difference is a note, not an error")
    ap.add_argument("--link", action="append", help="an address that must be in the description (repeatable)")
    ap.add_argument("--json", help="write the result to this json file")
    a = ap.parse_args()
    if a.mp3 and not os.path.isfile(a.mp3):
        ap.error(f"no such file: {a.mp3}")
    if not a.before and not (a.number is not None or a.title or a.guid or a.latest):
        ap.error("pick the episode (--number, --title, --guid, --latest) or use --before")

    rep = Report()
    try:
        feed = parse_feed(read_source(a.feed))
    except Exception as exc:
        rep.add("ERROR", f"cannot read the feed {a.feed}: {exc}")
        feed, ep = None, None
    if feed is not None:
        ep = check_before(feed, a, rep) if a.before else check_after(feed, a, rep)
    print(f"{'FAILED' if rep.errors else 'PASSED'}: {rep.errors} errors, {rep.warnings} warnings")
    if a.json:
        out = {"feed": a.feed, "mode": "before" if a.before else "after", "errors": rep.errors,
               "warnings": rep.warnings, "checks": rep.lines}
        if ep:
            out["episode"] = {k: v for k, v in ep.items() if k not in ("dt", "description", "index")}
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
