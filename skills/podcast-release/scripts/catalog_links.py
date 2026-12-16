#!/usr/bin/env python3
"""Links to one episode on Apple Podcasts, Spotify and Pocket Casts, found from the show's RSS feed - no browser.

  python3 catalog_links.py https://example.com/feed.xml --title "Jane Example"
  python3 catalog_links.py https://example.com/feed.xml --latest --spotify-show https://open.spotify.com/show/<id> --json links.json

The episode is picked in the feed by part of the title, guid, number or --latest. Then:

1. Apple Podcasts. The show is found by the iTunes Search API with the feed URL (several directory entries can
   share one feed: the one with the most episodes is tried first), or given with --apple-id. The episode is looked
   up by its guid in the iTunes lookup of the show. The lookup lags behind the directory: a fresh episode shows on the
   show's page on Apple Podcasts earlier, so if the lookup does not have it yet, the link is taken from that page
   (JSON-LD, workExample) by the episode title. Every link is opened with redirects, up to three tries: it counts
   only if the final address has ?i=<episode id> and the page title (og:title) is the episode title - a request
   to a fresh episode sometimes lands on the show's page instead.
2. Spotify. The show is given with --spotify-show (link or id: open the show in Spotify, Share, Copy link to show);
   Spotify has no public search. The episode ids are read from the show's public page and each is checked with
   Spotify's oEmbed (its title must equal the episode title). --spotify-episode checks a link you already have.
3. Pocket Casts. The show comes from the Apple Podcasts ID (pca.st/itunes/<id> leads to the show on Pocket Casts) or
   --pocketcasts-uuid; the episode is matched in the show's episode list by the file address or the title.
   The link is to the episode itself (pca.st/episode/<uuid>), not to the show.

A directory that does not have the episode yet gets "not yet" and the time to check again: directories read feeds
on their own schedule, and a new episode reached them within about three hours in our measurement.

Only reads. Exit code 0 - the episode is in the feed (whatever the directories say), 1 - the feed could not be read
or has no such episode, 2 - wrong arguments. Requests go out with a plain User-Agent without personal data.
The parse_* functions take the raw responses from the directories, so they can be tested without the network.
Python 3.10+, standard library only.
"""
import os, sys
if os.name == "nt" and not sys.flags.utf8_mode:  # Windows: read and write files as UTF-8
    import subprocess; sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]]))
import argparse, gzip, html, json, re, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

USER_AGENT = "Mozilla/5.0 (compatible; podcast-release/1.0)"
NS = {"itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd"}
PICKUP_HOURS = 3


# ---------- network ----------

def fetch(url, timeout=25):
    """(final address, bytes): follows redirects, unpacks gzip that some servers send without saying so."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data, final = r.read(), r.geturl()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return final, data


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None


def redirect_target(url, timeout=25):
    """Where the first redirect of an address points (the Location header), without following it."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return urllib.parse.urljoin(url, e.headers.get("Location", ""))
        raise


def read_source(src):
    if src.startswith("file://"):
        src = src[7:]
    if not re.match(r"^https?://", src):
        with open(os.path.expanduser(src), "rb") as f:
            data = f.read()
        return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    return fetch(src, timeout=30)[1]


# ---------- feed ----------

def norm(s):
    s = html.unescape(s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().casefold()


def parse_feed(data):
    """Channel title and items of an RSS feed (feed order)."""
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
        num = (it.findtext("itunes:episode", namespaces=NS) or "").strip()
        items.append({"index": i, "title": (it.findtext("title") or "").strip(),
                      "guid": (it.findtext("guid") or "").strip(), "pubDate": pub, "dt": dt,
                      "type": (it.findtext("itunes:episodeType", namespaces=NS) or "full").strip().lower(),
                      "number": int(num) if num.isdigit() else None,
                      "enclosure_url": enc.get("url") if enc is not None else None})
    return {"title": (ch.findtext("title") or "").strip(), "items": items}


def select(items, number=None, title=None, guid=None, latest=False):
    """(episode, problem)."""
    if guid:
        hit = [x for x in items if x["guid"] == guid]
        return (hit[0], None) if hit else (None, f"no episode with guid {guid}")
    if title:
        exact = [x for x in items if norm(x["title"]) == norm(title)]
        hit = exact or [x for x in items if norm(title) in norm(x["title"])]
        if len(hit) > 1:
            return None, "the title matches several episodes: " + "; ".join(f'"{x["title"]}"' for x in hit[:5])
        return (hit[0], None) if hit else (None, f'no episode with "{title}" in the title')
    reg = [x for x in items if x["type"] not in ("trailer", "bonus")]
    if number is not None:
        hit = [x for x in reg if x["number"] == number]
        return (hit[0], None) if len(hit) == 1 else (None, f"{len(hit)} episodes with number {number}")
    if latest:
        if reg and all(x["dt"] for x in reg):
            return max(reg, key=lambda x: x["dt"]), None
        return (reg[0], None) if reg else (None, "the feed has no regular episodes")
    return None, "pick the episode: --title, --guid, --number or --latest"


# ---------- parsing the catalogs' answers (testable without the network) ----------

def norm_feed_url(u):
    u = (u or "").strip()
    u = re.sub(r"^https?://", "", u, flags=re.I)
    host, _, rest = u.partition("/")
    return (host.lower() + "/" + rest).rstrip("/")


def parse_itunes_search(data, feed_url):
    """Apple ids of shows whose feedUrl is this feed, the one with the most episodes first."""
    d = json.loads(data)
    hits = [r for r in d.get("results", []) if norm_feed_url(r.get("feedUrl")) == norm_feed_url(feed_url)
            and r.get("collectionId")]
    hits.sort(key=lambda r: (-(r.get("trackCount") or 0), r["collectionId"]))
    return [str(r["collectionId"]) for r in hits]


def parse_itunes_lookup(data, guid, title):
    """(episode id, how matched) in an iTunes lookup answer: by episodeGuid, else by the exact title."""
    eps = [r for r in json.loads(data).get("results", []) if r.get("wrapperType") == "podcastEpisode"]
    for r in eps:
        if guid and r.get("episodeGuid") == guid:
            return str(r["trackId"]), "guid"
    for r in eps:
        if norm(r.get("trackName")) == norm(title):
            return str(r["trackId"]), "title"
    return None, ""


def parse_apple_show_page(page, title):
    """Episode id from the JSON-LD of a show page in Apple Podcasts (workExample), by the exact title."""
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            d = json.loads(block)
        except ValueError:
            continue
        for w in (d.get("workExample") or []) if isinstance(d, dict) else []:
            m = re.search(r"[?&]i=(\d+)", w.get("url") or "")
            if m and norm(w.get("name")) == norm(title):
                return m.group(1)
    return None


def og_title(page):
    m = (re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', page)
         or re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="og:title"', page))
    return html.unescape(m.group(1)) if m else ""


def apple_page_is_episode(final_url, page, track_id, title):
    """(yes or no, detail): the final address has ?i=<id> and og:title is the episode title."""
    t = og_title(page)
    if f"i={track_id}" in final_url and norm(t) == norm(title):
        return True, f"final address has ?i={track_id}, og:title = episode title"
    return False, f"final address {urllib.parse.unquote(final_url)}, og:title \"{t}\""


def spotify_id(value, kind="show"):
    """The 22-character id from a Spotify link or the id itself."""
    m = re.search(rf"{kind}[/:]([A-Za-z0-9]{{22}})", value or "") or re.fullmatch(r"([A-Za-z0-9]{22})", value or "")
    return m.group(1) if m else None


def parse_spotify_show_page(page):
    """Episode ids on a Spotify show page, in page order, without repeats."""
    seen = []
    for i in re.findall(r"episode[/:]([A-Za-z0-9]{22})", page):
        if i not in seen:
            seen.append(i)
    return seen


def parse_spotify_oembed(data):
    return json.loads(data).get("title") or ""


def parse_pocketcasts_redirect(url):
    """Pocket Casts show uuid from the address pca.st/itunes/<id> leads to."""
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", url or "")
    return m.group(1) if m else None


def parse_pocketcasts_episodes(data, title, enclosure_url):
    """Episode uuid in Pocket Casts' episode list of a show: by the file address, else by the exact title."""
    d = json.loads(data)
    eps = d.get("podcast", d).get("episodes", [])
    for e in eps:
        if enclosure_url and e.get("url") == enclosure_url:
            return e["uuid"]
    for e in eps:
        if norm(e.get("title")) == norm(title):
            return e["uuid"]
    return None


# ---------- catalogs ----------

def apple(feed_url, feed_title, ep, apple_id=None, country="us", no_lookup=False):
    """dict: link (or None), show id, source, check."""
    out = {"link": None, "show": apple_id, "source": "", "check": ""}
    ids = [apple_id] if apple_id else []
    if not ids:
        q = urllib.parse.urlencode({"media": "podcast", "entity": "podcast", "term": feed_title,
                                    "country": country, "limit": 200})
        ids = parse_itunes_search(fetch(f"https://itunes.apple.com/search?{q}")[1], feed_url)
        if not ids:
            out["check"] = (f'no show with this feed URL in the Apple search for "{feed_title}": '
                            "is the show submitted to Apple Podcasts? Pass --apple-id if it is")
            return out
    track = None
    if not no_lookup:
        for sid in ids[:3]:
            q = urllib.parse.urlencode({"id": sid, "entity": "podcastEpisode", "country": country, "limit": 200})
            track, how = parse_itunes_lookup(fetch(f"https://itunes.apple.com/lookup?{q}")[1], ep["guid"], ep["title"])
            if track:
                out["show"], out["source"] = sid, f"iTunes lookup, by {how}"
                break
    if not track:
        sid = ids[0]
        out["show"] = sid
        page = fetch(f"https://podcasts.apple.com/{country}/podcast/id{sid}")[1].decode("utf-8", "replace")
        track = parse_apple_show_page(page, ep["title"])
        if not track:
            out["check"] = "neither the lookup nor the show page has the episode yet"
            return out
        out["source"] = "show page on Apple Podcasts (the lookup does not have it yet)" if not no_lookup \
            else "show page on Apple Podcasts (lookup skipped)"
    link = f"https://podcasts.apple.com/{country}/podcast/id{out['show']}?i={track}"
    for n in range(3):
        try:
            final, body = fetch(link)
            ok, detail = apple_page_is_episode(final, body.decode("utf-8", "replace"), track, ep["title"])
        except (urllib.error.URLError, OSError) as exc:
            ok, detail = False, f"error {exc}"
        if ok:
            out["link"], out["check"] = link, detail
            return out
        if n < 2:
            time.sleep(3)
    out["check"] = f"{link} does not lead to the episode ({detail}): try again later"
    return out


def spotify(ep, show=None, episode=None, limit=60):
    """dict: link (or None), check. Without a show or an episode link Spotify is skipped."""
    out = {"link": None, "check": ""}
    if episode:
        eid = spotify_id(episode, "episode")
        if not eid:
            out["check"] = f"not a Spotify episode link: {episode}"
            return out
        t = parse_spotify_oembed(fetch(f"https://open.spotify.com/oembed?url=https://open.spotify.com/episode/{eid}")[1])
        if norm(t) == norm(ep["title"]):
            out["link"], out["check"] = f"https://open.spotify.com/episode/{eid}", "oEmbed title = episode title"
        else:
            out["check"] = f'the link is another episode: "{t}"'
        return out
    sid = spotify_id(show, "show")
    if not sid:
        out["skipped"] = True
        out["check"] = ("give the show with --spotify-show (in Spotify open the show, Share, Copy link "
                        "to show) - Spotify has no public search")
        return out
    try:
        page = fetch(f"https://open.spotify.com/show/{sid}")[1].decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        out["unchecked"] = True
        out["check"] = (f"the show page returned {exc.code}: copy the episode link in Spotify (episode, Share, "
                        "Copy link) and check it with --spotify-episode")
        return out
    ids = parse_spotify_show_page(page)
    for eid in ids[:limit]:
        try:
            t = parse_spotify_oembed(fetch(f"https://open.spotify.com/oembed?url=https://open.spotify.com/episode/{eid}")[1])
        except (urllib.error.URLError, OSError, ValueError):
            continue
        if norm(t) == norm(ep["title"]):
            out["link"], out["check"] = f"https://open.spotify.com/episode/{eid}", "oEmbed title = episode title"
            return out
    out["check"] = f"not among the {min(len(ids), limit)} episodes on the show page"
    return out


def pocketcasts(ep, apple_id=None, uuid=None):
    out = {"link": None, "show": uuid, "check": ""}
    if not uuid:
        if not apple_id:
            out["skipped"] = True
            out["check"] = "no Apple Podcasts ID to find the show (or pass --pocketcasts-uuid)"
            return out
        uuid = parse_pocketcasts_redirect(redirect_target(f"https://pca.st/itunes/{apple_id}"))
        if not uuid:
            out["check"] = f"pca.st/itunes/{apple_id} does not lead to a show: is it on Pocket Casts?"
            return out
        out["show"] = uuid
    data = fetch(f"https://podcast-api.pocketcasts.com/podcast/full/{uuid}")[1]
    e = parse_pocketcasts_episodes(data, ep["title"], ep["enclosure_url"])
    if e:
        out["link"], out["check"] = f"https://pca.st/episode/{e}", "episode in the show's list"
    else:
        out["check"] = "not in the show's episode list yet"
    return out


def main():
    for stream in (sys.stdout, sys.stderr):  # Cyrillic titles and questions on Windows, where a pipe is cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("feed", help="feed URL (https://...) or a path to a local copy of the feed")
    ap.add_argument("--title", help="part of the episode title")
    ap.add_argument("--guid", help="the episode's <guid>")
    ap.add_argument("--number", type=int, help="<itunes:episode> of the episode")
    ap.add_argument("--latest", action="store_true", help="the newest regular episode")
    ap.add_argument("--feed-url", help="the public feed URL, if the first argument is a local copy")
    ap.add_argument("--apple-id", help="the show's Apple Podcasts ID (the number after id in its address)")
    ap.add_argument("--apple-no-lookup", action="store_true", help="skip the iTunes lookup, read the show page")
    ap.add_argument("--country", default="us", help="Apple storefront, default us")
    ap.add_argument("--spotify-show", help="link to the show on Spotify, or its id")
    ap.add_argument("--spotify-episode", help="a Spotify episode link to check instead of searching")
    ap.add_argument("--pocketcasts-uuid", help="the show's uuid on Pocket Casts, if the Apple Podcasts ID does not lead to it")
    ap.add_argument("--skip", default="", help="directories to skip, comma-separated: apple,spotify,pocketcasts")
    ap.add_argument("--json", help="write the result to this json file")
    a = ap.parse_args()
    if not (a.title or a.guid or a.number is not None or a.latest):
        ap.error("pick the episode: --title, --guid, --number or --latest")
    skip = {s.strip().lower() for s in a.skip.split(",") if s.strip()}
    feed_url = a.feed_url or a.feed

    try:
        feed = parse_feed(read_source(a.feed))
    except Exception as exc:
        print(f"cannot read the feed {a.feed}: {exc}")
        return 1
    ep, problem = select(feed["items"], a.number, a.title, a.guid, a.latest)
    if not ep:
        print(f"the episode is not in the feed: {problem}")
        return 1
    print(f'episode: "{ep["title"]}"\nguid: {ep["guid"] or "-"}\npublished: {ep["pubDate"] or "-"}')

    res = {"feed": feed_url, "show": feed["title"], "episode": {k: ep[k] for k in ("title", "guid", "pubDate",
                                                                                     "number", "enclosure_url")}}
    found = {}
    if "apple" not in skip:
        try:
            r = apple(feed_url, feed["title"], ep, a.apple_id, a.country, a.apple_no_lookup)
        except Exception as exc:  # one catalog must not stop the others
            r = {"link": None, "show": a.apple_id, "source": "", "check": f"error: {str(exc)[:200]}"}
        res["Apple Podcasts"] = r
        found["Apple Podcasts"] = r["link"]
        print(f"Apple Podcasts: {r['link'] or 'not yet'}" + (f"  (show id {r['show']})" if r.get("show") else ""))
        for k in ("source", "check"):
            if r.get(k):
                print(f"  {k}: {r[k]}")
    apple_show = (res.get("Apple Podcasts") or {}).get("show") or a.apple_id
    for name, key, fn in (("Spotify", "spotify", lambda: spotify(ep, a.spotify_show, a.spotify_episode)),
                          ("Pocket Casts", "pocketcasts", lambda: pocketcasts(ep, apple_show, a.pocketcasts_uuid))):
        if key in skip:
            continue
        try:
            r = fn()
        except Exception as exc:  # one catalog must not stop the others
            r = {"link": None, "check": f"error: {str(exc)[:200]}"}
        res[name] = r
        if not (r.get("skipped") or r.get("unchecked")):
            found[name] = r["link"]
        state = "skipped" if r.get("skipped") else "could not check" if r.get("unchecked") else "not yet"
        print(f"{name}: {r['link'] or state}")
        if r.get("check"):
            print(f"  check: {r['check']}")

    missing = [k for k, v in found.items() if not v]
    if missing:
        due = ep["dt"] + timedelta(hours=PICKUP_HOURS) if ep["dt"] else None
        if due and due <= datetime.now(timezone.utc):
            advice = (f"it is more than {PICKUP_HOURS} hours since release: check that the show is listed in "
                      f"{', '.join(missing)} and that the directory reads this feed URL")
        else:
            advice = (f"directories pick up a new episode within about {PICKUP_HOURS} hours; check again"
                      + (f" after {due.astimezone().strftime('%Y-%m-%d %H:%M')} local time" if due else " later"))
        res["not_yet"], res["advice"] = missing, advice
        print(f"not yet: {', '.join(missing)} - {advice}.")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
