# Spotify for Creators

Checked on 16 December 2026 against Spotify's help: [Publishing audio episodes](https://support.spotify.com/us/creators/article/publishing-audio-episodes/), [Finding and enabling your RSS feed](https://support.spotify.com/us/creators/article/finding-and-enabling-your-rss-feed/), [Claiming your podcast](https://support.spotify.com/us/creators/article/claiming-your-podcast-on-spotify-for-creators/), [New episodes not appearing](https://support.spotify.com/us/creators/article/new-episodes-or-podcast-updates-not-appearing-on-listening-platforms/). In the browser: not checked yet. Button and section names below are the help's, not read from the site; the list at the end says what to confirm on a test show.

## When this file applies

The show is hosted on Spotify for Creators (https://creators.spotify.com): the dashboard has a "New episode" button, and the show's feed address is on anchor.fm, `https://anchor.fm/s/<id>/podcast/rss` (seen in Apple's directory entries of such shows, not stated in the help). Only shows hosted with Spotify can publish through Spotify for Creators. A show hosted elsewhere (Podster or any other hosting) and only claimed here gets its episodes from its own feed: upload them on that hosting.

## Once per show

- **A verified account.** Spotify asks to verify the account before the first episode; the verification email comes when the account is created.
- **Several shows in one account:** the avatar or the menu in the top-right corner, "Add a new show".
- **The RSS feed appears after the first published episode:** Settings, Availability, "RSS Distribution" further down that screen. It has to be turned on there before other catalogs can use it.
- **Spotify does not send the show to other catalogs.** The host submits the feed address to Apple Podcasts and the others once (each catalog has its own form and login); some catalogs also pick up feeds on their own.
- **The email address becomes public** with the feed: give the show its own mailbox before turning the feed on.

## Uploading an episode (web)

1. creators.spotify.com, "New episode", "Select a file". MP3, M4A or WAV, mono or stereo. No size limit, but a large file takes longer and can fail if the connection drops. Spotify asks to keep embedded artwork, ID3 tags and other metadata in an MP3 as small as possible.
   Through Claude in Chrome a file over 10 MB goes in parts (SKILL.md, "An mp3 over 10 MB"). The selector of the audio field and what the form shows when the upload is finished are not checked.
2. "Details": the title and the description (from `description.md`, with chapters).
3. "Content checks": the help says to make the selections there but does not list them. Whether the explicit flag is set here is not checked.
4. "Additional details": season and episode number, episode artwork.
5. "Publish date": "Now" publishes at once; "Schedule" sets a date and time, shown in your local time. An episode without a scheduled time goes live on Spotify at once.
6. **Draft:** to save the work and come back later, close the editor with the X in the top-right corner (the help). A scheduled episode goes back to a draft from the episode's three-dot menu, "Revert to draft". Use the draft until the host's "yes" to publishing.

Before "Now" or "Schedule", read every field back with a script and compare it with the plan (SKILL.md, "Fields and publishing").

## After publishing

- **Spotify:** the episode is on Spotify at once. Its link: in Spotify, the episode, Share, Copy link; check it with `catalog_links.py <feed> --title "..." --spotify-episode <link>`.
- **The feed check:** `feed_check.py` against the uploaded file. Whether Spotify keeps the file byte for byte (`<enclosure length>` equal to the file) is not checked; if only the size differs and the length matches, run with `--host-reencodes` and write the result into this file.
- **Other catalogs** read the feed. Spotify's help gives up to 24 hours for changes to reach all platforms; the measurement in SKILL.md (about three hours) was on a Podster feed.

## Claiming a show hosted elsewhere

For a show on Podster or another hosting: creators.spotify.com, "Find an existing show", "Somewhere else", the RSS feed address or the Spotify link of the show. Spotify sends an 8-digit code to the email address in the feed. A show can be claimed only once; after that the admin invites others. Episodes still come from the hosting's feed. The verification code goes to the host: the agent does not enter it.

## Not checked in the browser

To confirm on a test show, then move each line up into the steps with the date:

- [ ] The names of "New episode", "Select a file", "Details", "Content checks", "Additional details", "Publish date" on the site as of the check.
- [ ] Whether closing the editor with the X keeps the episode as an unpublished draft, and where drafts are listed.
- [ ] What "Content checks" holds and where the explicit flag is.
- [ ] Whether there is an episode type (full, trailer, bonus) and whether the episode number is filled in by itself.
- [ ] The selector of the audio file field, whether it accepts a file put together from parts by a script, and what the form shows when the upload has finished.
- [ ] Artwork limits (size, format) for episode artwork.
- [ ] Whether `<enclosure length>` in the feed equals the uploaded file, and how soon the episode appears in the feed after "Now".
- [ ] Where the dashboard shows the episode's Spotify link.
- [ ] Whether a second show in an account that already has one works as the help says.
