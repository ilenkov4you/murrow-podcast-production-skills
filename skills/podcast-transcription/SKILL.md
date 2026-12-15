---
name: podcast-transcription
description: Transcribe podcasts, interviews, talks and webinars - download the audio from YouTube, a podcast page, an RSS feed or a direct link, transcribe it with local Whisper on macOS, Linux or Windows (free, in the background, resumable after an interruption), check the raw transcript for typical Whisper failures and format it by your project's rules - speakers, light cleanup, corrected names and terms, timestamps, a header. Use when asked to transcribe, convert to text, summarize or archive a podcast, live stream, interview, talk, call recording or YouTube video, to find what someone said in an episode, or to collect material for posts - even if the word "transcript" is not used. For editing your own episode with word timestamps, use podcast-editing.
license: MIT
compatibility: Python 3.10+ (setup.sh installs 3.12 with uv) and ffmpeg. macOS (mlx-whisper on Apple Silicon), Linux and Windows (faster-whisper, NVIDIA GPU optional; Windows through Git Bash or WSL).
---

# Transcribing podcasts and talks

The path from a link to a formatted text: download the audio, transcribe it with local Whisper, read the raw text in full and format it by the rules. The scripts are in `scripts/` next to this file (below `<skill>` is the folder of this SKILL.md: Claude Code fills it in as `${CLAUDE_SKILL_DIR}`, other agents give it when they load the skill); all working files (audio, raw transcripts, logs) go to the cache folder: `~/Library/Caches/podcast-transcription/` on macOS, `~/.cache/podcast-transcription/` on Linux and Windows, or the `PODCAST_CACHE` environment variable (`scripts/common.sh`). Below `<cache>` is that folder. Only the formatted text goes into the repository.

## Before you start

- Read the formatting rules of your project. Keep them in a file (for example, `transcripts/RULES.md`) with a sample of a finished transcript. If there are no rules, propose them (speakers, cleanup, timestamps, header, a "for posts" section if you need one) and ask.
- Ask which episodes are needed and why: for an archive, for a style guide, for posts. The purpose decides how detailed the extra sections should be.

## Environment

```bash
sh <skill>/scripts/setup.sh
```

Installs Whisper, yt-dlp and ffmpeg into `~/.local/whisper-env` without Homebrew or apt. Whisper is mlx-whisper on a Mac with Apple Silicon and faster-whisper on Linux, Windows and Intel Macs (`WHISPER_BACKEND=faster` forces it on any machine); faster-whisper uses an NVIDIA GPU when CUDA 12 and cuDNN 9 are installed and the CPU otherwise. If the environment exists, updates the packages. The system Python may be too old or missing, so the environment is built on Python 3.12 via uv. On Windows run the `.sh` scripts in Git Bash (Claude Code's Bash on Windows) or WSL; the environment's Python is then `~/.local/whisper-env/Scripts/python.exe`. The whisper-large-v3-turbo model (1.5 GB) is downloaded on the first transcription into `~/.cache/huggingface`.

If YouTube stops giving audio, run `setup.sh` first: a fresh yt-dlp usually helps.

## Download

```bash
sh <skill>/scripts/fetch.sh <url> <YYYY-MM-name>
```

- The file name is the episode date and a short Latin name: `2026-07-change-leaders`. The formatted text is saved under the same name later.
- Next to the mp3 goes the metadata `<name>.info.json`: title, channel, date, description. A YouTube description often has the episode timeline, handy for checking topics.
- If a podcast page does not give the file, find the podcast's RSS feed, take the `<enclosure url=...>` of the episode and pass that direct link to `fetch.sh`. There will be no metadata then: fill the header from the episode page.
- The script prints the duration. Add up the durations and tell the user how long the transcription will take.
- The transcription queue follows the download order: `fetch.sh` appends the name to `<cache>/jobs/order.txt`. For another order, download in that order or edit the file (one name per line).

## Transcription

```bash
sh <skill>/scripts/run.sh [--lang <code>] [--prompt "names and terms"] [--model small]
```

- Transcribes, one by one, every downloaded episode without a raw transcript, in download order (`jobs/order.txt`; episodes not in it go after, alphabetically). The process is detached from Claude and keeps the machine awake (`caffeinate` on macOS, `systemd-inhibit` on Linux). Don't run `tr.py` directly through Bash with `run_in_background`: such a process dies when the session closes.
- Episodes downloaded after the start are picked up by the queue: the order is re-read after every episode. So you can start `run.sh` on the first episodes and keep downloading while it runs. An episode that fails is skipped until the end of the run; the error is in `jobs/queue.log`.
- If the process was interrupted or the queue has finished ("all done" in `jobs/queue.log`), run `run.sh` again: finished episodes are skipped, and the interrupted one starts over. While the queue is running, a second start does nothing.
- `--lang` sets the language (`en`, `ru`, `de`, ...); you can also set the `WHISPER_LANG` environment variable. Without it, Whisper detects the language from the start of each file, which fails on intros in another language: pass it when you know it. The language is saved in the raw transcript, and `check.py` uses it.
- `--prompt` tells Whisper names and terms, for example `--prompt "Podcast. Jane Example, Acme Books, The Paper Garden."`. Add the names of the host and the guests if you know them. The prompt is one for the whole run, so for a batch list the names of all speakers. Whisper uses only the last 223 tokens of the prompt, and the start of a long one is lost: put the most important at the end.
- `--model` (or `WHISPER_MODEL`): large-v3-turbo by default; `small` or `medium` on a slow CPU, at the cost of names and rare words.
- Speed with mlx-whisper on an M1 with 8 GB is about 2.4 times faster than real time: a 90-minute episode takes about 40 minutes. A single queue overnight with nothing else running - 4.7-4.8 times; with six parallel Claude sessions - about 3 times. Give an estimate by the speed of the first 10 minutes, not by these numbers. Heavy programs, especially a browser with many tabs, slow it down. One episode runs at a time; parallel runs don't help, the GPU and memory are the limit.

Check progress:

```bash
sh <skill>/scripts/status.sh
```

To get a notification, run the wait `sh <skill>/scripts/wait.sh [name]` through Bash with `run_in_background`. With a name it returns as soon as that episode is ready, without a name - when the whole queue is done. Don't poll the status in a loop. While transcription runs, format the episodes that are ready.

## Check

```bash
python3 <skill>/scripts/check.py [name ...] [--context] [--lang <code>] [--phrases file.txt]
```

- Run it when the transcription is ready, especially if there are many episodes and you won't read them all (raw material for analysis, an archive of streams). Without names it checks everything in `raw/`; a name can contain an asterisk: `'2024-*-show-*'`. A hundred transcripts are checked in seconds.
- What it looks for: loops (one phrase 8 times in a row or 5 times over more than 10 seconds), gaps longer than a minute, letters in the wrong script for the language (a wrong `--lang`), fewer than 60 words a minute, and phrases Whisper writes over silence ("Thanks for watching", "Subtitles by ..."). Under every place it looks at the audio: silence - no speech lost; sound - the place is worth listening to.
- The built-in list of hallucinated phrases is English. For other languages add the typical ones in a file, one regular expression per line, and pass it with `--phrases` (Whisper's usual hallucinations are the local equivalents of "to be continued", "subtitles by", "thanks for watching", "subscribe"). A ready list for Russian: `hallucinations-ru.txt` next to this file.
- A repeat in the last 2 minutes is a tail after the speech ends and does not affect the text. A hallucinated phrase over sound is not shown: in live streams people really do say "subscribe".
- Timestamps inside a loop are inaccurate. If the loop is preceded by similar phrases with variations, speech may be distorted there too, even when the repeat itself sits on silence. Look with `--context`.
- The script measures silence in the audio, so check before deleting the audio from the cache. Write the result into your work log together with the list of transcripts.

## Formatting

1. Join the raw transcript into paragraphs and read it in full, not selectively:

   ```bash
   python3 <skill>/scripts/paragraphs.py <cache>/raw/<name>.json <scratchpad>/<name>.txt
   ```

   A 90-minute episode is about 13 thousand words and 140 paragraphs. Read in parts of 45 paragraphs.

2. Write the formatted text by your project's rules. What matters:
   - **Speakers.** Whisper does not tell speakers apart. Mark them by meaning: who asks, who talks about their company or book, who addresses whom by name. A change of speaker often happens inside a paragraph, without a pause. If unsure, write "[speaker?]".
   - **Light cleanup.** Remove "um", "you know", broken repeats and false starts. Keep the speakers' own wording and colloquial turns: transcripts are also material for describing a person's voice.
   - **Typical Whisper mistakes:** names of products, methods, books and authors come out misspelled or split. Keep a list of the usual mishearings in your rules (for example, "Acme books" -> "Acme Books", "Jane Exampel" -> "Jane Example") and check against it. Fix obvious mishearings by meaning, when the context leaves no doubt.
   - **Don't guess.** Unclear names - "[surname unclear]", a doubtful place - "[?]". Facts not in the recording (a host's surname, a job title) come only from the episode description or the podcast page. If you took something from your own knowledge, tell the user so they can check.
   - **Song lyrics** are not reproduced even if quoted in the recording. Replace them with a "[song lyrics]" mark.
   - Put a timestamp on every line by the paragraph where it starts, as `**Name** [0:12:34] text`. The next step makes them exact.

3. Refine the timestamps against the raw transcript:

   ```bash
   python3 <skill>/scripts/timecodes.py <cache>/raw/<name>.json transcripts/<name>.md
   ```

   The script moves the timestamp of each line to where it starts in the recording. Short lines like "Yes" match weakly; the script leaves those timestamps alone and lists them.

4. Show the user the file and list separately what is worth checking: names you couldn't make out, facts not from the recording, places with "[?]".

## Result

- The formatted text goes into your project's transcripts folder (for example, `transcripts/<name>.md`). Audio and raw JSON stay out of the repository.
- A transcript counts as done only when the formatted text is in the project folder. The cache is for audio and raw JSON, not for the result. In a batch queue (an archive of streams, a course), format each file into the project as soon as it is transcribed, not only the ones you analyse further, and note in your work log which folder holds the texts: otherwise transcripts stay only in the cache and get forgotten.
- Note in your work log which episodes are transcribed and what is left to check.
- The audio in the cache can be deleted once the episode is formatted and checked: it can always be downloaded again. Raw JSON files are small; keep them: they let you refine timestamps again.
