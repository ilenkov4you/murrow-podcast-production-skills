# Another hosting provider

For a hosting provider without its own file here. Written on 16 December 2026; nothing in it depends on a particular site.

## How it goes

1. **Before the release** - everything in SKILL.md, section 1, the same way: the final file, `feed_check.py --before` on the show's feed, the number, the texts, the guest's consent, the host's "yes".
2. **The upload is the host's job.** The agent gives every field as a block to copy: title, short description, description with chapters, number, season, episode type, explicit, the artwork file and the path to the mp3, with its size in bytes and its length. If the provider can save a draft, the host saves one first and publishes after the "yes".
3. **The feed URL.** Ask the host for it: providers show it in the show's settings, usually under "RSS", "Distribution" or "Directories". `https://example.com/feed.xml` in the examples stands for it.
4. **After the host says it is published** - everything from SKILL.md, section 3, on: `feed_check.py` against the uploaded file, `catalog_links.py`, the message to the guest, the announcements.

If the size in the feed differs from the file and the length matches, the provider re-encodes uploads: run `feed_check.py` with `--host-reencodes` and note it for the next release.

## Adding a hosting provider

If the agent can drive the provider's form in a browser and the host wants it to, describe the provider in its own file next to this one, the way `podster.md` does it:

- the date of the check and what it was checked with (a real release, a test show, the provider's help);
- the feed URL pattern and how to tell from it that a show is hosted by this provider;
- once per show: account, feed, directories;
- the form: its address, every field with its selector, the audio field for the parts method in SKILL.md, what the form shows when the upload has finished;
- publishing: which button publishes, which saves a draft, how to schedule and in which time zone;
- after: whether the size in the feed equals the file, how soon the episode is in the feed;
- what is not checked yet, as a checklist.
