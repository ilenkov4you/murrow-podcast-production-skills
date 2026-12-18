# Offline checks of the guest prep and release scripts: no network, no Whisper.
#   check_questions.py  - hypothetical questions and blocks without a question about a choice, English and Russian
#   feed_check.py       - a local RSS feed against local mp3 files: size, length, number, the next number
#   catalog_links.py    - parsing of Apple, Spotify and Pocket Casts answers on saved samples
#   tests/test_*.py     - the editing scripts that need no Whisper (sound check, overlaps, fillers, build edge cases), each on synthetic sound
# Runs on macOS, Linux and Windows; GitHub Actions runs it after tests/smoke.py (.github/workflows/smoke.yml).
#   python tests/offline.py [workdir]
# ffmpeg (FFMPEG, ~/.local/whisper-env or PATH) makes real mp3 files and lets feed_check.py compare lengths;
# without it the files are plain bytes and the length check is skipped by the script itself.
import importlib.util, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GP = os.path.join(ROOT, "skills", "podcast-guest-prep", "scripts")
RL = os.path.join(ROOT, "skills", "podcast-release", "scripts")
PY = sys.executable
for stream in (sys.stdout, sys.stderr):  # the scripts print Cyrillic; a Windows pipe is cp1252
    stream.reconfigure(encoding="utf-8", errors="replace")
W = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="podcast-offline-")
os.makedirs(W, exist_ok=True)
failed = []


def run(expect, *args):
    r = subprocess.run([PY, "-I"] + [str(a) for a in args], text=True, capture_output=True, encoding="utf-8")
    name = " ".join(os.path.basename(str(a)) for a in args[:3])
    ok = r.returncode == expect
    print(("ok    " if ok else "FAIL  ") + f"{name} -> exit {r.returncode} (expected {expect})", flush=True)
    if not ok:
        print(r.stdout[-1500:], r.stderr[-1500:])
        failed.append(name)
    return r


def write(name, text):
    p = os.path.join(W, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


# --- check_questions.py -------------------------------------------------------------------------
CQ = os.path.join(GP, "check_questions.py")

en_bad = write("en-bad.md", """# Run sheet
## Block 1: the first shop
- What would you do if the shop closed tomorrow?
- Tell us about the first shelves?
""")
en_good = write("en-good.md", """# Run sheet
## Block 1: the first shop
- When you opened the first shelves, what won out: the bestsellers or the books you loved?
- What did you expect from the first year, and what actually happened?
## Quick-fire round [blitz]
- Paper or e-book?
""")
ru_bad = write("ru-bad.md", """# Программа
## Блок 1: первый магазин
- Что бы вы сделали, если бы магазин закрылся завтра?
- Расскажите про первые полки?
""")
ru_good = write("ru-good.md", """# Программа
## Блок 1: первый магазин
- Когда вы открывали первые полки, что победило: бестселлеры или книги, которые вы любите?
- Чего вы ждали от первого года и что вышло на деле?
## Блиц
- Бумажная или электронная?
""")
guest_doc = write("for-guest.md", """Questions we may ask:
- When you left the publisher, what did you choose between?
- Если бы вы начинали заново, что бы изменили?
""")
r = run(1, CQ, en_bad)
if "error" not in r.stdout.lower():
    failed.append("check_questions en: no error line"); print("FAIL  no 'error' line for a hypothetical English question")
run(0, CQ, en_good)
run(1, CQ, ru_bad)
run(0, CQ, ru_good)
run(1, CQ, "--errors-only", guest_doc)
run(2, CQ, os.path.join(W, "missing.md"))


# --- feed_check.py ------------------------------------------------------------------------------
def ffmpeg():
    for p in (os.environ.get("FFMPEG"), os.path.expanduser("~/.local/whisper-env/bin/ffmpeg"),
              os.path.expanduser("~/.local/whisper-env/Scripts/ffmpeg.exe"), shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    return None


FF = ffmpeg()
mp3 = {}
for n, sec in ((1, 4), (2, 6), (3, 8)):
    p = os.path.join(W, f"ep{n}.mp3")
    if FF:
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={sec}",
                        "-c:a", "libmp3lame", "-b:a", "64k", p], check=True)
    else:
        with open(p, "wb") as f:
            f.write(os.urandom(4000 * n))
    mp3[n] = (p, os.path.getsize(p), sec)
other = os.path.join(W, "ep2-other-build.mp3")
with open(mp3[2][0], "rb") as f:
    data = f.read()
with open(other, "wb") as f:
    f.write(data + b"\0" * 4096)


def item(n, title, typ="full"):
    p, size, sec = mp3[n]
    num = f"<itunes:episode>{n}</itunes:episode>" if typ == "full" else ""
    return f"""<item><title>{title}</title><guid>guid-{n if typ == 'full' else 't'}</guid>
<pubDate>Fri, {10 + n:02d} Dec 2026 12:00:00 +0000</pubDate><itunes:episodeType>{typ}</itunes:episodeType>{num}
<itunes:duration>{sec}</itunes:duration><description>Links: https://example.com/ep{n}</description>
<enclosure url="https://example.com/ep{n}.mp3" length="{size}" type="audio/mpeg"/></item>"""


feed = write("feed.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>Example Show</title>
{item(3, "Jane Example: the paper garden")}
{item(2, "John Sample: second guest")}
{item(1, "Trailer of the show", "trailer")}
{item(1, "Ann Test: the first guest")}
</channel></rss>""")
FC = os.path.join(RL, "feed_check.py")
run(0, FC, feed, "--number", 2, "--mp3", mp3[2][0])
run(1, FC, feed, "--number", 2, "--mp3", other)
run(0, FC, feed, "--title", "paper garden", "--mp3", mp3[3][0], "--link", "https://example.com/ep3")
run(1, FC, feed, "--title", "paper garden", "--link", "https://example.com/missing")
run(0, FC, feed, "--before", "--number", 4, "--title", "A new guest")
run(1, FC, feed, "--before", "--number", 3)
run(1, FC, feed, "--before", "--number", 4, "--title", "Jane Example: the paper garden")

# --- catalog_links.py: parsing only ----------------------------------------------------------------
spec = importlib.util.spec_from_file_location("catalog_links", os.path.join(RL, "catalog_links.py"))
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)
checks = []


def check(name, cond):
    checks.append(name)
    if not cond:
        failed.append("catalog_links: " + name)
        print("FAIL  catalog_links:", name)


s = json.dumps({"results": [
    {"collectionId": 111, "trackCount": 5, "feedUrl": "https://example.com/feed.xml/"},
    {"collectionId": 222, "trackCount": 9, "feedUrl": "http://EXAMPLE.com/feed.xml"},
    {"collectionId": 333, "trackCount": 50, "feedUrl": "https://other.example.com/feed.xml"}]})
check("iTunes search: the feed's entries, most episodes first", cl.parse_itunes_search(s, "https://example.com/feed.xml") == ["222", "111"])
lk = json.dumps({"results": [{"wrapperType": "track"},
    {"wrapperType": "podcastEpisode", "trackId": 1000000000001, "episodeGuid": "g-1", "trackName": "First"},
    {"wrapperType": "podcastEpisode", "trackId": 1000000000002, "episodeGuid": "g-2", "trackName": "Jane Example: the paper garden"}]})
check("iTunes lookup by guid", cl.parse_itunes_lookup(lk, "g-2", "x") == ("1000000000002", "guid"))
check("iTunes lookup by title", cl.parse_itunes_lookup(lk, "nope", "jane example:  the paper GARDEN") == ("1000000000002", "title"))
check("iTunes lookup, nothing", cl.parse_itunes_lookup(lk, "nope", "nope") == (None, ""))
page = '<html><script type="application/ld+json">' + json.dumps({"@type": "PodcastSeries", "workExample": [
    {"name": "First", "url": "https://podcasts.apple.com/us/podcast/first/id222?i=1000000000001"},
    {"name": "Jane Example: the paper garden", "url": "https://podcasts.apple.com/us/podcast/jane/id222?i=1000000000002"}]}) + '</script></html>'
check("Apple show page", cl.parse_apple_show_page(page, "Jane Example: the paper garden") == "1000000000002")
check("Apple show page, missing episode", cl.parse_apple_show_page(page, "Missing") is None)
check("Apple episode page", cl.apple_page_is_episode("https://podcasts.apple.com/us/podcast/jane/id222?i=1000000000002",
      '<meta property="og:title" content="Jane Example: the paper garden">', "1000000000002", "Jane Example: the paper garden")[0])
check("Apple link that lands on the show", not cl.apple_page_is_episode("https://podcasts.apple.com/us/podcast/show/id222",
      '<meta property="og:title" content="Example Show">', "1000000000002", "Jane Example: the paper garden")[0])
check("og:title entities", cl.og_title('<meta content="A &amp; B" property="og:title">') == "A & B")
check("Spotify id from a link", cl.spotify_id("https://open.spotify.com/show/4FYpq3lSeQMAhqNI81O0Cn?si=abc") == "4FYpq3lSeQMAhqNI81O0Cn")
check("Spotify id from a URI", cl.spotify_id("spotify:episode:0123456789abcdefABCDEF", "episode") == "0123456789abcdefABCDEF")
check("Spotify id, nonsense", cl.spotify_id("nonsense") is None)
sp = 'href="/episode/AAAAAAAAAAAAAAAAAAAAA1" x "spotify:episode:BBBBBBBBBBBBBBBBBBBBB2" href="/episode/AAAAAAAAAAAAAAAAAAAAA1"'
check("Spotify show page", cl.parse_spotify_show_page(sp) == ["AAAAAAAAAAAAAAAAAAAAA1", "BBBBBBBBBBBBBBBBBBBBB2"])
check("Spotify oEmbed", cl.parse_spotify_oembed('{"title": "Jane Example: the paper garden", "html": "<iframe>"}') == "Jane Example: the paper garden")
check("Pocket Casts redirect", cl.parse_pocketcasts_redirect(
    "https://pocketcasts.com/podcast/example-show/c59b45b0-0bc4-012e-fb02-00163e1b201c") == "c59b45b0-0bc4-012e-fb02-00163e1b201c")
pc = json.dumps({"podcast": {"episodes": [
    {"uuid": "u-1", "title": "First", "url": "https://example.com/ep01.mp3"},
    {"uuid": "u-3", "title": "Renamed in the app", "url": "https://example.com/ep03.mp3"},
    {"uuid": "u-2", "title": "Second guest", "url": "https://cdn.example.com/x.mp3"}]}})
check("Pocket Casts episode by file address", cl.parse_pocketcasts_episodes(pc, "whatever", "https://example.com/ep03.mp3") == "u-3")
check("Pocket Casts episode by title", cl.parse_pocketcasts_episodes(pc, "second GUEST", "https://example.com/other.mp3") == "u-2")
check("Pocket Casts, nothing", cl.parse_pocketcasts_episodes(pc, "nope", None) is None)
with open(feed, "rb") as f:
    items = cl.parse_feed(f.read())["items"]
check("feed: latest regular episode", cl.select(items, latest=True)[0]["guid"] == "guid-3")
check("feed: by number", cl.select(items, number=2)[0]["guid"] == "guid-2")
print(f"ok    catalog_links.py parsing: {len(checks)} checks")

# The editing scripts that need no Whisper: every test_*.py next to this file, each in its own work folder.
TESTS = os.path.dirname(os.path.abspath(__file__))
for t in sorted(f for f in os.listdir(TESTS) if f.startswith("test_") and f.endswith(".py")):
    run(0, os.path.join(TESTS, t), os.path.join(W, t[:-3]))

print("ffmpeg:", FF or "not found, lengths not compared")
if failed:
    sys.exit("FAILED: " + "; ".join(failed))
print("offline checks passed")
