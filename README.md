# Murrow: podcast production skills

[![smoke test](https://github.com/ilenkov4you/murrow-podcast-production-skills/actions/workflows/smoke.yml/badge.svg)](https://github.com/ilenkov4you/murrow-podcast-production-skills/actions/workflows/smoke.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

From guest research to a published episode: guest notes and questions, transcript, cuts, a ready mp3 and release checks. Works in Claude Code, GitHub Copilot and other AI agents.

If you want them, also a 16:9 video, subtitles and vertical clips, and free local transcription of any podcast or talk. Runs on macOS, Linux and Windows. In Claude Code it installs as a plugin with two background agents; GitHub Copilot CLI, Gemini CLI and other agents that read `SKILL.md` get the four skills.

https://github.com/user-attachments/assets/640ff4a7-92ce-4718-96d7-851810721260

*Claude Code edits 41 seconds of Apollo 13 Mission Control audio with these skills (its 1 min 12 s of work sped up), then before and after. Audio: NASA, [Apollo 13 Mission Control audio (CAPCOM loop)](https://archive.org/details/A13_T708_HR1L_CH14.wav), 13 April 1970.*

The audio side works with any recording. The video side expects a Zoom recording of two people side by side.

![From a recording to an episode: transcript, cut plan, build, checks](docs/pipeline.svg)

## What you get from one recording

- **An mp3** at -16 LUFS with a true peak under -1 dBTP: teaser, title music, the conversation with slips and long pauses cut (and, for a tight edit, hesitation sounds and broken-off words), short cross-fades at the joins, the room's own sound in the pauses instead of digital silence, outro music if you want it, cover art and tags.
- **A 16:9 video** at -14 LUFS from a Zoom recording: both speakers side by side with name labels, the same cuts, a title card; `.srt` subtitles; a sync check of picture against sound after every cut.
- **Vertical 9:16 clips** with burned-in subtitles and a hook title.
- **Texts**: a description with chapters and the books or links mentioned, a transcript with speakers and timestamps (speakers come from Zoom's separate audio tracks, if you record them), and `editing.md` with every cut, the reason for it and a "What to check" list for the human.

On a real 52-minute episode this took about an hour of Claude Code's work and an hour of machine time on a MacBook Air M1, with no input from the host until the final listen. The skills are used to produce the Russian-language book podcast "Fabrika Knig" (https://fabrikaknig.com).

## Before the recording and after the edit

- **Guest prep** (`podcast-guest-prep`): collects notes on the guest from their books, site, interviews and appearances on other podcasts, with every number dated and every fact linked; writes a run sheet for the host with blocks on debatable points, the show's regular segment and a closing segment that comes back to the opening; writes questions about choices the guest has already made instead of "what would you do if" and checks them with a script in English and Russian; drafts a message and a document for the guest with the questions and a recording checklist, for the host to send.
- **Release** (`podcast-release`): runs the pre-release checks (the final file, the next episode number from the feed, the guest's consent), uploads the episode to Spotify for Creators or Podster through your browser and keeps it as a draft until the host says "yes", checks the RSS feed against the mp3 (size, length, number), finds the episode's links on Apple Podcasts, Spotify and Pocket Casts, and drafts a message to the guest and short announcements. With any other hosting provider, the host uploads the file; the checks work with any RSS feed.

## Why it works this way

Editing a conversation by hand means listening to the whole recording in an audio editor, marking slips and pauses, setting loudness, laying in the music, exporting, and doing it all again when something changes. Here the agent does the mechanics from text:

- cuts are decided by reading the transcript, each with a reason, and every cut boundary is moved to the quietest point nearby;
- the build is a script driven by a json "recipe", so a change of music, title card or a returned piece is a rebuild in minutes, and every version of the episode can be rebuilt from Git;
- the sound is cleaned by measurement: `audio_check.py` measures background noise, hum, rumble, clicks and sibilance of each track and suggests a gentle filter chain, every filter with its reason, plus 30-second before and after samples at one loudness for the host to hear; with a finished episode as a reference, it also evens out the colour of the voice;
- the checks a human tends to skip are scripted: lost speech in the transcript, loudness and true peak of each file, loudness side by side with an earlier episode, picture-to-sound sync after every cut, and, with Zoom's separate tracks, every place where both people talk at once.

The human keeps the decisions: format, music, disputed cuts. The agent writes them into "What to check" instead of deciding.

## Install

**Claude Code**, as a plugin (four skills and two agents):

```
/plugin install podcast-production --marketplace ilenkov4you/murrow-podcast-production-skills
```

On Claude Code older than 2.1.275, add the marketplace first: `/plugin marketplace add ilenkov4you/murrow-podcast-production-skills`, then `/plugin install podcast-production@murrow`.

**GitHub Copilot CLI, Gemini CLI and other agents that read `SKILL.md`**, the four skills:

```
npx skills add ilenkov4you/murrow-podcast-production-skills
```

It asks which agents to install for (or name them: `-a github-copilot gemini-cli`). The two background agents (`podcast-editor`, `guest-researcher`) work only in Claude Code; in other tools, the main session runs the same steps. Tested on macOS with GitHub Copilot CLI 1.0.127 and Gemini CLI 0.73.0: each found the skills, installed the environment and built the mp3 of a short recording by itself.

**Gemini CLI**, as an extension with the four skills: `gemini extensions install https://github.com/ilenkov4you/murrow-podcast-production-skills`. Gemini CLI reads the two files in `agents/` as its own subagents, rejects them and says so during install; the skills work anyway.

By hand: copy the four folders in `skills/` into `~/.claude/skills/` (or `.claude/skills/` of a project, or your agent's skills folder) and the two files in `agents/` into `~/.claude/agents/`. The skills work without the agents; the agents keep hours of Whisper and ffmpeg output and dozens of research pages out of your main session.

Then install the environment once. Ask the agent "Set up the podcast transcription environment", or run `setup.sh` from the `podcast-transcription` skill yourself (`sh skills/podcast-transcription/scripts/setup.sh` in a clone of this repository). It puts Python 3.12, Whisper, yt-dlp and ffmpeg into `~/.local/whisper-env` without Homebrew, apt or admin rights. The first transcription downloads the Whisper model (about 1.5 GB).

There are no hooks to install.

## Use

Ask the agent, for example:

> Edit episode 3. Source ~/Movies/my-podcast/03-jane/zoom.mp4, the conversation starts at 2:05. Format: audio and video, plus three vertical clips. Language: en. Names for Whisper: Jane Example, Acme Books, The Paper Garden. Title card ~/Movies/my-podcast/brand/card-03.png, music ~/Movies/my-podcast/brand/theme.mp3.

> Transcribe these three episodes of a podcast and format them by transcripts/RULES.md: <links>

> Help me prepare for my interview with Jane Example, author of The Paper Garden. We're recording on Zoom on Thursday at 15:00, audio only. Her site: example.com.

> Publish episode 3 on Spotify for Creators and get the links to it on Apple Podcasts and Spotify.

## What you need

- **macOS, Linux or Windows.** Transcription uses mlx-whisper on a Mac with Apple Silicon and faster-whisper everywhere else; `setup.sh` picks one. On Windows, Claude Code runs the scripts in Git Bash, which it needs anyway; WSL works too.
- **Python 3** only to bootstrap (or [uv](https://docs.astral.sh/uv/) instead). `setup.sh` installs everything else.
- **Optional: an NVIDIA GPU** with CUDA 12 and cuDNN 9. faster-whisper then transcribes on the GPU and the video is encoded with NVENC; without one, both run on the CPU.
- **Font files** (.ttf or .otf) for name labels, a text title card and clip subtitles; their paths are settings.
- **Disk space** for the source recording and the builds: an hour of 1080p Zoom video plus builds is a few GB.
- To use your own ffmpeg, set the `FFMPEG` environment variable; it needs libmp3lame, libass, freetype and an H.264 encoder.
- **For guest prep:** web search and page fetching in your agent. Without them the skill works from files you give it (the guest's site saved as a page, posts, earlier interviews).
- **For the upload:** a browser the agent can drive, in Claude Code the [Claude in Chrome](https://claude.com/claude-in-chrome) extension, signed in to your hosting account. Without one, you upload the file and the agent gives you every field to paste and checks the rest.

Settings: the transcription language is `--lang <code>` or `WHISPER_LANG` (without it Whisper detects the language); the model is `--model` or `WHISPER_MODEL` (large-v3-turbo by default, `small` or `medium` on a slow CPU); the video encoder is chosen by itself and can be forced with `VIDEO_ENCODER`. The format of `plan.json`, `edl.json` and `shorts.json` is in the header of each script and in `examples/`.

## What it installs, downloads and sends

- **Installs:** Whisper (mlx-whisper or faster-whisper), yt-dlp, imageio-ffmpeg (which provides ffmpeg) and numpy from PyPI into `~/.local/whisper-env`, using `setup.sh`. If you don't have uv, it goes into `~/.local/whisper-boot` first; if you don't have Python 3.12, uv downloads it.
- **Downloads:** the Whisper large-v3-turbo model (about 1.5 GB) from Hugging Face into `~/.cache/huggingface` on your first transcription; and, when you ask, audio from YouTube, a podcast page or a direct link (through yt-dlp).
- **Reads:** your show's RSS feed; public web pages, public Telegram channels, YouTube pages and the Internet Archive, for guest research.
- **Sends:** the show title, the feed URL and episode IDs to Apple Podcasts search, Spotify and Pocket Casts, to find an episode's public links.
- **Keeps on your computer:** recordings, transcripts and notes, as files. Transcription runs locally. The skills have no server of their own and collect no usage data.
- **Uploads:** an episode to your own hosting account, in your own browser, and only when you ask.

## Speed

- Mac with Apple Silicon, mlx-whisper, large-v3-turbo: 0.9 to 2.4 times faster than real time on a MacBook Air M1 with 8 GB, depending on what else is running. Video is encoded by the Mac's hardware encoder.
- Linux and Windows with an NVIDIA GPU: faster-whisper and NVENC, see [faster-whisper's benchmarks](https://github.com/SYSTRAN/faster-whisper#benchmark).
- CPU only: the large model is slow on a CPU, so the skills ask Claude to estimate the time from the first 10 minutes; `--model small` trades accuracy on names for speed. Video is encoded with libx264 (`X264_PRESET=veryfast` makes it faster).

## How the editing goes

1. `trw.py` -> `words.json`; `gaps.py` and `regap.py` -> `words-final.json` with lost speech restored; `audio_check.py` suggests `audio_pre`, the sound cleanup, and the host picks it after a listen.
2. Claude reads the conversation (`text_out.py source`) and writes `plan.json`: start, end and every cut with a reason. For a tight edit, `fillers.py` adds candidates: hesitation sounds Whisper doesn't write, fillers, broken-off words; repeated words and restarted phrases go to you as a list, and you choose what to cut. `plan.py` turns `plan.json` into the list of kept pieces in `edl.json`.
3. `build.py` builds the mp3 (and the video, subtitles and `timemap.json`); `shorts.py` builds the clips.
4. Checks: length, loudness and peak of each file, loudness against an earlier episode (`compare_with`), frame count, `sync.py`, overlaps (`overlaps.py`). Texts: `editing.md` (cut table and "What to check"), `description.md` with chapters, `shorts.md`, and the transcript (`speakers.py` with separate tracks).

## What's inside

```
.claude-plugin/               plugin.json, marketplace.json and the directory listing icon
plugin.json                   the same plugin for GitHub Copilot CLI (Agent Plugins 1.0)
gemini-extension.json         the four skills as a Gemini CLI extension
skills/
  podcast-editing/            the editing procedure (SKILL.md) and its scripts
    scripts/
      trw.py                  Whisper transcript with word timestamps
      gaps.py                 finds speech Whisper lost after long pauses
      regap.py                re-transcribes those places and patches the words in
      text_out.py             conversation as text: in source time (to read) or in episode time (for the transcript)
      plan.py                 cut plan (plan.json) -> kept pieces, boundaries snapped to silence, long pauses shortened
      audio_check.py          sound check: noise, hum, clicks, sibilance -> a suggested audio_pre with before/after samples
      overlaps.py             places where both people talk at once, from Zoom's separate audio tracks
      fillers.py              candidates for a tight edit: hesitation sounds Whisper didn't write, fillers, stutters
      build.py                mp3, 16:9 video, .srt subtitles, timemap.json from edl.json
      shorts.py               vertical 9:16 clips with burned-in subtitles and a hook title
      speakers.py             speakers from Zoom's separate audio tracks -> transcript with names and timestamps
      jumps.py                finds Zoom layout changes over every frame
      tiles.py                measures Zoom tile rectangles in a frame
      sync.py                 checks picture-to-sound sync of the finished video against the source
      bg.sh, bgwait.sh        long jobs in the background that survive the end of a Claude session
      whisper_backend.py      mlx-whisper or faster-whisper, whichever the machine runs
      video_codec.py          videotoolbox, NVENC or libx264, whichever works
    examples/                 filled-in plan.json, edl.json and shorts.json (all names and paths are placeholders)
  podcast-guest-prep/         guest notes, run sheet and drafts for the guest (SKILL.md)
    references/               show settings, templates for the notes, run sheet and guest document, rules for questions
    scripts/
      check_questions.py      finds blocks with no question about a choice already made, and hypothetical questions
  podcast-release/            the release procedure (SKILL.md)
    hosts/                    Spotify for Creators, Podster, any other hosting provider
    scripts/
      feed_check.py           checks the episode in the RSS feed against the mp3 (size, length, number); gives the next number before a release
      catalog_links.py        finds the episode's links on Apple Podcasts, Spotify and Pocket Casts
  podcast-transcription/      download, transcribe, check and format any podcast or talk
    scripts/
      setup.sh                installs Python, Whisper, yt-dlp and ffmpeg into ~/.local/whisper-env
      fetch.sh                downloads audio from YouTube, a podcast page or a direct link
      run.sh, queue.sh        background transcription queue that survives the end of a Claude session
      status.sh, wait.sh      progress and a wait for the background job
      tr.py                   transcribes one file (phrase timestamps)
      check.py                finds loops, gaps, wrong language and hallucinated phrases
      paragraphs.py           joins a raw transcript into readable paragraphs
      timecodes.py            snaps the timestamps of a formatted transcript to the recording
agents/
  podcast-editor.md           runs the editing mechanics of one episode in the background
  guest-researcher.md         collects material on a guest: the web, or a public Telegram channel
tests/smoke.py                the whole chain on a short speech file; GitHub Actions runs it on Linux, Windows and macOS
tests/offline.py              the question check, the feed check, parsing of saved directory responses and the test_*.py
                              files (sound check, overlaps, fillers, build edge cases), all offline
```

## Limitations

- The video layout is fixed: a Zoom recording of two people side by side, each tile cropped to 8:9 for the 16:9 video and to 9:8 for vertical clips stacked on top of each other. One speaker or three and more need changes in `build.py` and `shorts.py`. Audio-only episodes have no such limit.
- Speakers are told apart only with Zoom's separate audio tracks ("Record a separate audio file for each participant"); `speakers.py` handles two. Audio processing is chosen by measurement: high-pass, a hum notch, de-click, gentle noise reduction, de-essing and an EQ toward a reference episode, then loudness and a limiter. Room echo is not removed: none of these filters does that. Where both people talk at once, the shared track keeps the overlap; `overlaps.py` lists such places for a listen and changes no sound.
- Video is 25 fps; loudness targets are -16 LUFS for the mp3 and -14 LUFS for the video, set in the code.
- The agent can't hear the result: the music, the joins and disputed cuts need a human listen, and the skill always asks for one.
- The built-in list of phrases Whisper hallucinates over silence is English; for other languages add your own with `check.py --phrases` (a ready list for Russian: `skills/podcast-transcription/hallucinations-ru.txt`).
- Download audio only from sources you have the right to use.
- The upload is described for two hosting providers: Spotify for Creators (tested in the browser as far as saving a draft, on 16 December 2026; publishing and the RSS feed there are not tested yet) and Podster (tested on real releases). With other providers, you upload by hand.
- Guest research reads public web pages and public Telegram feeds. LinkedIn, Instagram, Threads and other platforms behind a login are read only in your own browser or from posts you save to a file; the agent runs no paid scrapers.

Built with Claude Code by Dmitrii Ilenkov — https://ilenkov.com

## License

MIT, see [LICENSE](LICENSE). Whisper (mlx-whisper or faster-whisper), yt-dlp and ffmpeg are installed separately by `setup.sh` under their own licenses and are not part of this repository.
