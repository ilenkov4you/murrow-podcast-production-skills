# Spotify for Creators

Tested on 16 December 2026 in the browser (Claude in Chrome) on a test show: creating a second show in an account, the episode form, uploading a 27-second mp3 and saving it as a draft. Publishing and the feed were not tested: a draft is not in the feed. Also Spotify's help: [Publishing audio episodes](https://support.spotify.com/us/creators/article/publishing-audio-episodes/), [Finding and enabling your RSS feed](https://support.spotify.com/us/creators/article/finding-and-enabling-your-rss-feed/), [Claiming your podcast](https://support.spotify.com/us/creators/article/claiming-your-podcast-on-spotify-for-creators/), [New episodes not appearing](https://support.spotify.com/us/creators/article/new-episodes-or-podcast-updates-not-appearing-on-listening-platforms/). Lines marked "help" are from the help only.

## When this file applies

The show is hosted on Spotify for Creators (https://creators.spotify.com): the sidebar of the show has a "+ Create" button and the Episodes page a "New episode" button. The show's feed URL is on anchor.fm, `https://anchor.fm/s/<id>/podcast/rss` (seen in Apple's directory entries of such shows; not in the help, not checked on our test show). A show hosted elsewhere (Podster or any other hosting provider) and only claimed here has no "+ Create": its episodes come from its own feed, so upload them to that provider.

## Logging in

creators.spotify.com, "Log in", "Continue with Spotify". If the browser already has a Spotify session, this logs in without a password; otherwise Spotify asks for one. Logging in is the host's job: the agent clicks "Continue with Spotify" only after the host says they are logged in to Spotify in that browser.

## Once per show

- **A second show in the same account works:** the avatar in the top-right corner, "Add a new show", "Create a new show". Trap: clicking "Create a new show" made an empty "Untitled Show" at once, and its "Set up your show" step then made another show with the name entered, leaving the untitled one behind. After setting up, open the avatar menu or "Your shows" and tell the host about any empty "Untitled Show"; deleting it is the host's decision.
- **The setup form:** "Show name" (up to 100 characters), "Description" (600), "Creator name" (80, filled with the account's name), "Category", "Language"; "Next" leads to "Choose your show art". **Show art is required** - "Next" stays disabled without it; a 1400 x 1400 JPEG was accepted, then a crop step, "Next".
- **A verified account.** The new show's checklist showed "Email address verified" (the account was verified earlier); the help says the verification email comes when the account is created.
- **The RSS feed is off until the first episode is published.** Settings (sidebar), tab "Availability", "RSS Distribution": "You can enable your RSS feed here after your first episode is published", with a "Turn on" button. Until it is on, Apple Podcasts, Pocket Casts and other directories get nothing: the episode is only on Spotify.
- **Spotify does not send the show to other directories.** The same tab lists Amazon Music, Apple Podcasts, Castbox, Goodpods, iHeartRadio, Pocket Casts and Overcast with links to submit the feed; the host submits it once to each (each has its own form and login). The tab also has a field for an Apple Podcasts claim code.
- **The email address becomes public** with the feed: give the show its own mailbox before turning the feed on.
- Turning the feed on and submitting it to directories are show settings: only by the host's word.

## Uploading an episode

1. In the show, "+ Create" in the sidebar (or "New episode" on the Episodes page) opens "Create episode" with three steps: "Upload", "Details", "Review". The audio field is `input#uploadAreaInput` (hidden; accepts mp3, m4a, aifc, aiff, ogg, wav, flac, mp4, mov). With Claude in Chrome, `find` it ("file input") and give it the file with `file_upload`; a file over 10 MB goes in parts (SKILL.md, "An mp3 over 10 MB") - not tested with a file in parts on this provider, the test file was under 10 MB.
   `file_upload` takes only files from folders the agent may read (the working folder or its temporary folder): a file elsewhere is refused, so copy it there first.
2. As soon as the file is chosen, the form moves to "Details" and the episode gets an id in the address (`/episode/<id>/wizard`). The bottom bar shows "Generating preview", then "Preview ready!" when the upload has finished.
3. "Details", "Episode info":
   - "Title" - `input[name=title]`, up to 200 characters; `form_input` or typing works.
   - "Description" - a rich text editor, up to 4000 characters. **Typing into it through Claude in Chrome broke the text** (letters dropped, the order reversed). Switch on "HTML" next to the label: the field becomes `textarea[name=description]`; set the HTML there with `form_input` (`<p>...</p>`, chapter lines as separate paragraphs), switch "HTML" off and read the editor's text back.
   - "Episode art" - the show art by default, "Change" for an episode's own.
   - "In this episode" - optional shortcuts to other Spotify items.
4. "Content checks": "Explicit content" (`input[name=podcastEpisodeIsExplicit]`, default "No") and "Promotional content" - ads, sponsorship (`podcastEpisodeContainsSponsoredContent`, default "No"). Both are the host's answers. "Add a poll" is optional.
5. "Additional details": "Episode type" - Full, Trailer, Bonus (radio `podcastEpisodeType`, default Full); "Season number" (`podcastSeasonNumber`) and "Episode number" (`podcastEpisodeNumber`) - **the episode number is not filled in by itself** (checked on a show with no episodes): enter the planned number.
6. "Spotify settings": "Auto-generated transcript" (Off by default), "Auto-generated chapters" (Off; the help says chapters can also come from the description), "Comments" (On). These change what listeners see: leave the defaults unless the host says otherwise.
7. "Next" leads to "Review and publish": "Publish date" - "Now" or "Schedule" ("All times are local"), a summary of the details, and a single "Publish" button. There is no separate draft button on this step.

Before "Publish", read every field back with a script and compare it with the planned values (SKILL.md, "Fields and publishing"); the Review step shows the summary to read.

## Draft

The X in the top-right corner of "Create episode" asks "Save draft? If you exit now, your episode will be saved as a draft." - "Save draft" closes the form and opens the Episodes page, where the episode has the status "Draft"; the show's home says "You have 1 draft episode." Use this until the host's "yes" to publishing. A scheduled episode goes back to a draft from the episode's three-dot menu, "Revert to draft" (help).

## After publishing (not tested in the browser)

- **Spotify:** the episode is on Spotify at once (help). Its link: in Spotify, the episode, Share, Copy link; check it with `catalog_links.py <feed> --title "..." --spotify-episode <link>`.
- **The feed check:** `feed_check.py` against the uploaded file, once RSS Distribution is on. Whether Spotify keeps the file byte for byte (`<enclosure length>` equal to the file) is not checked; if only the size differs and the length matches, run with `--host-reencodes` and write the result into this file.
- **Other directories** read the feed once it is on and submitted. Spotify's help pages say changes can take up to 24 hours to reach all platforms; the measurement in SKILL.md (about three hours) was on a Podster feed.

## Claiming a show hosted elsewhere

For a show on Podster or another hosting provider: the avatar, "Add a new show", "Find an existing show" ("Look up your podcast using its RSS feed or Spotify show link"). Spotify sends an 8-digit code to the email address in the feed (help). A show can be claimed only once; after that the admin invites others. Episodes still come from the provider's feed. The verification code goes to the host: the agent does not enter it.

## Still to check

- [ ] The feed URL of a show hosted here, whether `<enclosure length>` equals the uploaded file, and how soon a published episode appears in the feed.
- [ ] Whether the audio field takes a file put together from parts by a script (an mp3 over 10 MB).
- [ ] Where the dashboard shows the episode's Spotify link after publishing.
- [ ] Limits for episode artwork (the show art took 1400 x 1400 JPEG).
