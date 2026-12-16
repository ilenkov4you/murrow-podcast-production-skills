---
name: podcast-release
description: Release a podcast episode - pre-release checks, upload to Spotify for Creators, Podster or another hosting provider, feed check against the mp3, links on Apple Podcasts, Spotify and Pocket Casts, a draft message to the guest. Use for "publish the episode", "upload the episode to Spotify for Creators", "is the episode live on Apple Podcasts"; not for podcast-editing, podcast-transcription or podcast-guest-prep.
license: MIT
compatibility: Python 3.10+, standard library only; ffmpeg for the length check (the one installed by the setup.sh of podcast-transcription, or in PATH). The upload needs a browser the agent can drive - Claude in Chrome in Claude Code; without one the host uploads the file and everything else works.
---

# Podcast release

From a finished mp3 to an episode that is live and linked: checks before the release, the upload to the show's hosting provider, a check of the RSS feed against the file, the episode's links in podcast directories, a message to the guest and short announcements as drafts. Below, "the host" is the person who runs the show, and "the hosting provider" (or just "the provider") is the service that stores the audio and publishes the show's RSS feed; each provider has its own file in `hosts/`.

Scripts are in `scripts/` next to this file; below `<skill>` is the folder of this SKILL.md (Claude Code fills it in as `${CLAUDE_SKILL_DIR}`; other agents give it when they load the skill) and `$S` is `<skill>/scripts`. They need only Python 3.10+ (`python3`, or `~/.local/whisper-env/bin/python` from `podcast-transcription`), only read, and print `--help` with every option. Run them with `python3 -I`: they read responses from third-party servers.

## Which hosting provider: two branches

The episode is uploaded once, to the provider; Apple Podcasts, Spotify, Pocket Casts and other podcast directories read the show's RSS feed and pick the episode up from it. The two providers this skill knows split the work differently. If the show lives on **Spotify for Creators**, the episode is uploaded there and it is on Spotify at once; Apple Podcasts and the other directories get it only from the show's RSS feed, which stays off until the host turns it on after the first published episode and submits it to each directory (`hosts/spotify-for-creators.md`). If the show lives on **Podster**, a hosting provider for Russian-language podcasts, the episode is uploaded to Podster and Spotify picks it up from Podster's feed like any other directory; Spotify for Creators then only "claims" the show and cannot upload episodes for it (`hosts/podster.md`). To tell which case the host has, ask where they upload episodes, or look at the feed URL: `anchor.fm/s/<id>/podcast/rss` is a show hosted on Spotify for Creators, `podster.fm/rss.xml?pid=<id>` is Podster. Any other provider: `hosts/other.md` - the host uploads, the agent checks.

## Rules for every provider

- **Nothing is published without the host's explicit "yes" to this episode.** Ask one question that names everything that goes public: the episode and its number, the provider, now or at a set time - "Publish episode 7 'Jane Example: The Paper Garden' on Spotify for Creators now?". Write the question and the answer down word for word with the date (the episode's `release.md`, below). A "yes" to an earlier episode, to "the release process" or to a draft is not a "yes" to this one. If the provider can save a draft, the upload stays a draft until the "yes" comes.
- **Logins, passwords, confirmation codes, captchas and accepting new terms are the host's job.** The agent stops and asks; it does not create accounts.
- **Mute everything on the page first** (the browser rules below): hosting pages have players, and a directory page can start an episode by itself.
- **Only this episode.** Show settings (name, artwork, description, feed, email), other episodes and account settings are not touched, unless the host names the change.
- **The agent doesn't message anyone or post anything.** The message to the guest and the announcements are drafts; the host sends and posts them.
- **The email address in the RSS feed is public.** Anyone who opens the feed sees it, and some directories send ownership codes to it. Before the first episode, give the show its own mailbox, not the host's personal one.
- **Directories take time.** A new episode reached Apple Podcasts, Spotify and Pocket Casts within about three hours of the upload in our measurement (one release); Spotify's help pages say it can take up to 24 hours on all platforms. Don't say "the episode isn't there" before `catalog_links.py` has looked.

## 1. Before the release

- [ ] **The edit is accepted.** The host has listened to the first 20 seconds of the final mp3 (title music, teaser): the agent can't hear the music (`podcast-editing`, "What to check").
- [ ] **The final file.** The mp3 to upload is the final build from `podcast-editing` (`out/<name>.mp3`), not an earlier one. Note its size in bytes and its length: `python3 -I $S/feed_check.py <feed> --before --mp3 <file>` prints both. Keep this exact file: after the upload the feed is checked against it.
- [ ] **The episode number goes by release order,** not by the folder name: numbers change when guests are recorded in one order and released in another. `python3 -I $S/feed_check.py <feed> --before --number <N> --title "<title>"` names the next number from the feed and fails if the planned one is different or if an episode with the same title is already there. If the number differs, tell the host before the upload: the folders, the title card, the cover and the mp3 tags carry the number (`podcast-editing`, "Episode number" in `editing.md`), and a renumbering is a rebuild. Before renaming a folder, check that no folder with the new number exists.
- [ ] **Title, short description and description with chapters** come from `description.md` of `podcast-editing`. Only checked facts go in: a line marked to check is checked with a web search first, every link is opened (`curl -sIL <link>` returns 200), and "link needed" is resolved or the line removed - a link is never invented. The guest's role comes from the guest notes (`podcast-guest-prep`) or the host, not from the agent's memory.
- [ ] **The guest's consent.** The host asks the guest; the agent drafts the message with the files to look at (the mp3, the description) as a block to copy. The guest's answer is written down word for word. If the guest asks to cut something, the episode goes back to `podcast-editing`. Names and titles the agent is unsure of are searched on the web and shown to the host with what was found; only what neither the search nor the host knows goes to the guest.
- [ ] **Explicit content** is the host's call: ask the host if the conversation has swearing or adult topics. Each provider has its own switch.
- [ ] **Episode artwork,** if the show uses one per episode: a square image of the size the provider asks for (the provider's file in `hosts/`).
- [ ] **The host's "yes"** to this episode - the first rule above.

## 2. Upload

The upload goes through the provider's web form in a browser the agent can drive: in Claude Code that is the Claude in Chrome extension, where the host is already logged in to the provider's site. The steps and the form fields are in the provider's file. Where the agent has no browser (GitHub Copilot, Gemini CLI, a server), the host uploads the file and fills out the form; the agent gives every field as a block to copy - title, short description, description with chapters, number, season, explicit, artwork file - and goes on with the feed check when the host says it is published.

### Browser rules (Claude in Chrome)

- Load all the browser tools at once. Start with `tabs_context_mcp` with `createIfEmpty: true` and work in the tab it gives; don't touch the host's own tabs. Close the tab (`tabs_close_mcp`) as soon as the page is no longer needed: a tab keeps playing after the turn ends.
- **Mute first.** Every navigation is a `browser_batch` where the step right after `navigate` is `javascript_tool` with this script, before any wait or click:
  ```js
  document.addEventListener('play',e=>{e.target.muted=true;e.target.pause()},true);document.querySelectorAll('video,audio').forEach(m=>{m.muted=true;m.pause()})
  ```
  It mutes and pauses what plays now and what starts later. The Spotify web player once started an episode by itself on a show page.
- Read pages with scripts (`javascript_tool`, `get_page_text`, `read_page`, `find`); take a screenshot only when nothing else shows what you need.
- Form errors often don't show on screen: when "Save" seems to do nothing, read the response to the request (`read_network_requests`).
- If the browser tools stop responding ("not connected"), ask the host to open the Claude extension's side panel in Chrome: in one case, the extension reconnected only after that.
- A local file can't be opened in Chrome by a `file://` address, and a hosting page that requested a file from a local server (`127.0.0.1`) hung: don't serve the mp3 to the page from a local server.

### An mp3 over 10 MB

Claude in Chrome's `file_upload` takes at most 10 MB per call, and the same limit holds for all calls of one `browser_batch` together: a batch over the limit is refused whole, before anything runs. An episode mp3 is bigger, so it goes in parts and is put together inside the page:

1. Copy the mp3 to a temporary folder the agent may read and cut it: `split -b 9000000 episode.mp3 <tmp>/part-` (parts `part-aa`, `part-ab`, ... each under 10 MB). Note the size: `stat -f%z` on macOS, `stat -c%s` on Linux.
2. Add a temporary file field to the page: `const i=document.createElement('input');i.type='file';i.id='claude-part';i.setAttribute('aria-label','claude-part');document.body.appendChild(i);window.__parts=[]`. Find its ref with `find` ("claude-part" - the label makes `find` return it first).
3. Each part is its own batch, in name order: `file_upload` of the part into that ref, then `window.__parts.push(document.getElementById('claude-part').files[0]);window.__parts.length`.
4. Put the file together and give it to the provider's audio field (the selector is in the provider's file):
   ```js
   const fld=document.querySelector('<audio input selector>');const f=new File(window.__parts,'<name>.mp3',{type:'audio/mpeg'});const dt=new DataTransfer();dt.items.add(f);fld.files=dt.files;fld.dispatchEvent(new Event('input',{bubbles:true}));fld.dispatchEvent(new Event('change',{bubbles:true}));f.size
   ```
   The size must equal the `stat` size to the byte. Remove the temporary field: `document.getElementById('claude-part').remove()`.
5. Wait for the form to show the upload as finished (the provider's file says what that looks like). If the form does not take the file, describe what was tried and hand the upload to the host.

### Fields and publishing

- Fill in the fields with the planned values from section 1 (`description.md`, the checked number, the host's answers): title, short description, description with chapters, number, season, type, explicit, artwork. Text fields by ref with `form_input`; rich text editors by their own script (the provider's file).
- **Before publishing, read every field back with a script** and compare it with the planned values: title, descriptions as stored by the form's text editor, number, season, type, explicit, the name and size of the audio file, the artwork file. A number the provider filled in by itself that differs from the planned one stops the release: ask the host.
- Publish only after the host's "yes", and only as the host said: now, at a set time or as a draft. Right after, run the feed check: a form that looked saved may not have been.

## 3. Feed check

```bash
python3 -I $S/feed_check.py <feed> --title "<part of the title>" --mp3 <the uploaded file> --number <N> [--link <url> ...]
python3 -I $S/feed_check.py <feed> --latest --json <tmp>/feed-check.json
```

- `<feed>` is the feed URL or a path to a saved copy of the feed. The episode is picked by `--number`, `--title`, `--guid` or `--latest`; trailers and bonus episodes don't count in numbering.
- It checks that the episode is in the feed, that `<enclosure length>` equals the size of the file in bytes, that `<itunes:duration>` matches the file's length within 2 seconds (ffmpeg from `FFMPEG`, `~/.local/whisper-env` or `PATH`; without ffmpeg the length is skipped and the line says so), that the number is the expected one, used once and right after the previous episode, and that every `--link` is in the episode's description.
- Exit code 1 means a failed check. A size difference with the right length usually means another build was uploaded; some providers re-encode uploads; for them, `--host-reencodes` turns the difference into a note (the provider files in `hosts/` say which do).
- Without `<itunes:episode>` in the feed, numbers are counted by regular episodes, which is right only if the feed holds every episode.
- A missing episode right after "Save" is a reason to look at the provider's list of episodes before uploading again: a second upload makes a duplicate.

## 4. Links in podcast directories

```bash
python3 -I $S/catalog_links.py <feed> --title "<part of the title>" [--spotify-show <show link>] --json <tmp>/links.json
```

- **Apple Podcasts:** the show is found by its feed URL in Apple's search (or `--apple-id`); the episode by its guid. Apple's lookup lags behind the directory, so a fresh episode is taken from the show's page on Apple Podcasts, and a link counts only if it opens on the episode itself (`?i=` in the final address, the episode title on the page): a fresh episode link sometimes lands on the show page.
- **Spotify** has no public search: pass the show link (`--spotify-show`, from Spotify: the show, Share, Copy link to show). If the show page refuses the script, copy the episode link in Spotify and check it with `--spotify-episode`: the script compares the title through Spotify's oEmbed. A show hosted on Spotify for Creators is on Spotify at once.
- **Pocket Casts:** found through the show's Apple Podcasts ID; the link goes to the episode (`pca.st/episode/...`), not to the show.
- What is not there yet is printed as "not yet" with the time to look again: three hours after the release. In Claude Code, schedule that check (a scheduled task or a reminder); elsewhere tell the host when to ask. If an episode is still missing after three hours, check that the show is listed in that directory and that the directory reads this feed URL.
- Other directories (Yandex Music for Russian-language shows, YouTube, and so on) are found in the browser; the provider files in `hosts/` name what is known.

## 5. Message to the guest

- Draft it once the links work; the host sends it. Match the host's tone: ask for an earlier message of theirs as a sample, or keep it short and plain.
- Include a thank-you, one line on what the episode is about, and the links that already work: the episode page on the provider's site, Apple Podcasts, Spotify, Pocket Casts. Add something like "it'll be on Spotify later" only if it really isn't there yet.
- In a second block, write a short post the guest can share, in the first person, in the guest's voice: what the conversation was about, based on the episode description, plus one link. Don't put praise in the guest's mouth ("it was great"); the guest will edit the text.
- If the guest promised to share the episode, add that promise to the release log as an open item right away, or it will be forgotten.

## 6. Announcements

- Short drafts for the host's channels, as the host names them (newsletter, LinkedIn, Telegram, Threads, ...). One idea per post: a quote from the guest that stands on its own, a line on what the episode gives the listener, the link.
- A quote is taken from the transcript with its timestamp and checked against it: no quote made up or smoothed beyond recognition.
- Respect each platform's limits (Threads: 500 characters per post; a link or a second paragraph can go into a reply). Where the link goes - in the text or in the first comment - is the host's choice.
- The host's voice and rules for posts, if they have them in a file, come first. The host publishes.

## Release log

`release.md` in the episode folder next to `editing.md` and `description.md`: a status line ("Published 2026-12-16 18:05" or "Uploaded as a draft, not published"); the host's "yes" word for word with the date; the provider, the feed URL, the guid and the episode page; the result of `feed_check.py`; the directory links with the time each was found, and "not yet" with the time to check again; the drafts of the message to the guest and the announcements; open items (the guest's promise, links to add to the message). The next run starts from this file.

## Traps

- **A second upload instead of a fix.** If the feed does not show the episode right after "Save", look at the provider's list of episodes first (and at `feed_check.py --before --title`): a repeated upload makes a duplicate in every directory.
- **"No link" without a check.** Run `catalog_links.py` before telling anyone that a directory does not have the episode.
- **Apple's lookup lags.** The iTunes lookup returned a new episode later than the show's page on Apple Podcasts (2 h 56 min vs. 2 h 49 min after release, one measurement); `catalog_links.py` reads the page when the lookup is empty.
- **A Pocket Casts link to the show** instead of the episode: give the guest `pca.st/episode/...`.
- **Dates on the provider's site can be in another time zone** (Podster shows Moscow time): the release date you give the guest and put on the episode page comes from the feed's `pubDate` in the host's time zone.
- **Embedded artwork in the mp3.** `podcast-editing` puts the cover into the mp3 (`mp3_cover`); Spotify's help pages ask you to keep embedded artwork and tags small. A large embedded image is worth shrinking before the upload.
- **Captchas and new terms.** Some forms show a captcha or block saving until new terms are accepted (Podster); only the host passes them, in the same browser the agent works in.

## Time

On one real release (a 39 MB mp3 on Podster, a show already listed in podcast directories): the upload in five parts with all the field checks took the agent 3 minutes, the feed and directory check without a browser 2 minutes, the message to the guest, the text for the guest's post and three announcements with a proofreading pass under 20 minutes. The rest was waiting for the directories: Spotify and Pocket Casts within 2 h 37 min, Apple Podcasts within about 3 hours, so the whole release took about three hours, most of it just waiting. From the host: the "yes", edits to the announcements, sending and posting.
