---
name: podcast-editing
description: Edit a podcast episode with scripts, from any recording to a finished mp3 - Whisper transcript with word timestamps and a search for lost speech, cuts planned by the text with a reason for each, shortened pauses, loudness to standard (-16 LUFS mp3, -14 LUFS video, peak under -1 dBTP), teaser, title card with music, cover art in the mp3; from a Zoom recording of two people side by side also, if the host decided so, a 16:9 video, subtitles, vertical 9:16 clips and speakers by Zoom's separate audio tracks; picture sync check, episode texts with chapters, rebuilds and shifted timestamps. The heavy mechanics can run in the podcast-editor agent. Use when asked to edit, cut, assemble or rebuild a podcast episode, build the mp3 or video, add or shorten title music, make subtitles or short vertical clips, shift timestamps - even if the word "editing" is not used. Not for transcribing other people's podcasts or talks (podcast-transcription) and not for publishing.
license: MIT
compatibility: Python 3.10+ and ffmpeg, installed by the setup.sh of podcast-transcription. macOS (mlx-whisper on Apple Silicon), Linux and Windows (faster-whisper, NVIDIA GPU optional; Windows through Git Bash or WSL).
---

# Podcast editing

From a recording to a finished mp3 (any audio or video file; a 16:9 video, subtitles and vertical clips need a Zoom recording of two people side by side) through a plan that lives in text files: cuts are decided by reading the transcript, and every build can be repeated from the same settings.

Scripts are in `scripts/` next to this file, the format of their settings is described in the header of each script, and filled-in examples are in `examples/`. Python, Whisper and ffmpeg come from the `~/.local/whisper-env` environment of the `podcast-transcription` skill: `sh <skill>/../podcast-transcription/scripts/setup.sh` (mlx-whisper on a Mac with Apple Silicon, faster-whisper on Linux, Windows and Intel Macs, see `scripts/whisper_backend.py`). Below `<skill>` is the folder of this SKILL.md (Claude Code fills it in as `${CLAUDE_SKILL_DIR}`; other agents give it when they load the skill), `$S` is `<skill>/scripts` and `$PY` is `~/.local/whisper-env/bin/python` (on Windows `~/.local/whisper-env/Scripts/python.exe`; run the `.sh` scripts in Git Bash, which is Claude Code's Bash on Windows, or in WSL). The scripts find ffmpeg in this order: the `FFMPEG` environment variable, the ffmpeg in `~/.local/whisper-env`, `ffmpeg` in `PATH`.

Whisper model: large-v3-turbo by default; `--model small` (or `medium`) or the `WHISPER_MODEL` environment variable on a slow CPU, at the cost of names and rare words. faster-whisper uses an NVIDIA GPU when CUDA 12 and cuDNN 9 are installed and the CPU otherwise; on a CPU, estimate the time by the first 10 minutes.

Transcription language: `--lang <code>` (en, ru, de, ...) or the `WHISPER_LANG` environment variable; without either, Whisper detects the language itself. `trw.py` saves the language in `words.json`, and `regap.py` reuses it.

## Before you start

- **The format of the episode is the host's decision, asked before the build:** audio only, audio and video, short clips. Don't derive the format from a question the host asked, and don't decide it yourself: people change their minds about video several times, and each change is a rebuild.
- **Music at the start and at the end is the host's decision too:** title music after the teaser (`card_music`), outro music after the last words (`outro_music`), or none. An episode with no music at either end is hard to tell apart from a draft: a listener does not hear where it starts and where it ends.
- **Title card, cover and music are decided last and kept as parameters** (`card`, `card_music`, `outro_music`, `mp3_cover` in `edl.json`). If the name, artwork, guest photo or music is chosen in the middle of the build, every choice means another full rebuild. A guest photo for the card should be a studio portrait, not a frame from Zoom: a paused video frame usually catches the person mid-word.
- Where things live (an example layout; keep yours consistent):
  - working folder outside Git, e.g. `~/Movies/my-podcast/<NN-guest>/`: the source recording, working files, finished files in `out/`;
  - Git, e.g. `episodes/<NN-guest>/`: md files and a `build/` folder with the json settings, no media.
- Episode folders are named with a number and the guest's name. Numbers can change before release: before creating a folder, search for the guest's name in Git and in the working folders, so you don't create a second folder with another number.
- **Versions:**
  - Source recordings never change; they need two copies (two disks or a disk and the cloud) right after recording, before editing, not versions.
  - Versions are kept by the episode's "recipe" - `plan.json`, `edl.json`, `shorts.json`, scripts and texts - in Git. The working json lives next to the source (the scripts write `out/` next to the json, so they are not run from Git); after every change copy it to `build/` and commit. Don't make manual `*.bak` copies: a previous build is rebuilt from the source with the json of the right commit.
  - Of finished mp3 and video files keep only the published version: earlier builds can be rebuilt from the recipe.

## Session and agent

The mechanics of steps 1-4 can run in the `podcast-editor` agent (`agents/podcast-editor.md` of this plugin) in the background: Whisper, lost speech, `plan.json` with reasons, `plan.py`, `build.py`, `shorts.py`, loudness and length checks, episode texts, a copy of the json in `build/`, a progress note. Whisper and ffmpeg output and long waits stay in the agent's context instead of the context of the session that talks to the host.

The session:

- Before starting the agent, asks the host about the format, music, title card and cover, and puts the host's words into the task verbatim; anything the session adds itself is marked as its own addition. The task names the episode and number, the working folder and the Git folder, the source file and where the conversation starts in it, names and titles for the Whisper prompt, and the language. Without a format or decisions about the title card, the agent makes the transcript and the cut plan and stops before the build; the session continues it when the host answers.
- After the agent, reads its report and `editing.md`, asks the host the questions from "What to check" and asks them to listen to the first and the last 20 seconds. Names and titles marked "[?]" are first searched on the web and shown to the host with what was found ("The bank - Example Bank?").
- Starts a separate agent (a cheaper model is enough) for the formatted `transcript.md` from `episode-text.md` that the editing agent left, aligns the line timestamps and checks the ending and quick exchanges itself (section "1. Transcript with word timestamps").
- Hands a rebuild after the host's change to the same agent with the word "rebuild" and names the change.
- Commits the files the agent listed: the agent does not commit.
- Turns the "Suggestions for the skill" from the agent's note into questions to the host with what would change; it does not apply them silently.

## 1. Transcript with word timestamps

```bash
export PATH=~/.local/whisper-env/bin:~/.local/whisper-env/Scripts:$PATH   # mlx-whisper calls ffmpeg by name
ffmpeg -ss <start> -i source.mp4 -vn -ac 1 -ar 16000 interview-16k.wav
sh $S/bg.sh whisper $PY $S/trw.py interview-16k.wav words.json --lang <code> --prompt "<names, book titles>"
sh $S/bgwait.sh whisper   # in Bash with timeout 600000; repeat while it prints "still running"
```

- `podcast-transcription` writes timestamps of phrases, while cuts and subtitles need words - hence `trw.py`. `bg.sh` detaches the process (`setsid`, `nohup`) so it survives the end of the Claude session, keeps the machine awake (`caffeinate` on macOS, `systemd-inhibit` on Linux) and writes `whisper.log` and `whisper.pid`; `bgwait.sh` waits up to 9 minutes per call. Run builds and `sync.py` the same way. Speed with mlx-whisper on a MacBook Air M1 with 8 GB is 0.9 to 2.4 times real time: several parallel Claude sessions overheat the Mac.
- The prompt (`--prompt`) lists names and titles from the conversation, for example `"Jane Example, Acme Books, The Paper Garden"`. Whisper uses only the last 223 tokens of the prompt: put the most important names at the end.
- **Lost speech.** Whisper with word timestamps loses speech after long pauses (whole sentences of 8-28 seconds), and the transcript checker of `podcast-transcription` only catches gaps longer than a minute. Look for pauses between words longer than 1.2 seconds with sound louder than -35 dB under them; re-transcribe those pieces separately and put the words back:
  ```bash
  $PY $S/gaps.py words.json interview-16k.wav <start>           # places; the last line is a ready regap.py command
  $PY $S/regap.py transcribe interview-16k.wav <start> regap.json <a-b> ... --words words.json --prompt "..."
  $PY $S/regap.py patch words.json regap.json words-final.json --words-offset <start> --take <a-b>
  $PY $S/text_out.py source words-final.json text.txt           # the conversation by segments in source time - to read
  ```
  `transcribe` prints the first-pass and second-pass words side by side, and the second-pass words that start inside the pause - candidates, not confirmed losses: most candidates are familiar words from the edge of the pause shifted inside it. The prompt is the same as for `trw.py`: without it the second pass may not hear the names. End the `--take` window before a word that both passes have: second-pass times drift by half a second toward the end of the piece, and a window over the whole piece doubles words. Without `--take`, `patch` only converts word times to source time.
- The formatted transcript is written by a separate agent that the session starts after the editing agent; the input is `episode-text.md` from the working folder (a line per Whisper segment, episode time; written by `$PY $S/text_out.py episode edl.json out/timemap.json episode-text.md`, for an audio-only episode with `--track mp3` so the time follows the mp3). The agent places line timestamps by paragraph - align them with a script on the first six words of the line in the word stream converted to episode time with `out/timemap.json`, the way `timecodes.py` of `podcast-transcription` does it against a raw transcript in source time. Without separate tracks per speaker, the agent mixes up speakers on short replies: check the ending and quick exchanges yourself. If Zoom recorded a separate audio file for each participant, `speakers.py` gives every word its speaker by the loudness of the tracks and by each track's own Whisper transcript, joins the words into turns and renders `transcript.md` with names and timestamps (`prepare`, `assign`, `render`, details in the header of the script).

## 2. Cuts

- Cuts are made by the text: in `plan.json`, for each cut - the time of the first word cut and the first word kept, and the reason (slips with a correction, a repeat after an interruption, someone moving away from the microphone, talking to the chat or the audience, promo codes). `$PY $S/plan.py plan.json` moves each boundary to the quietest point nearby (20 ms windows), shortens pauses (quieter than -42 dB for longer than 1.6 seconds -> 0.7) and writes the list of kept pieces into `edl.json` and `cuts.tsv`. Check its summary line (was, kept, cuts, pauses) against the plan.
- Cut only the technical. What the guest or the host says on substance stays, even if it is controversial: such places go to "What to check", and the host decides. A teaser at the start is the editor's choice and also goes to "What to check".
- The human-readable list of cuts is a table in `editing.md`: what was cut and why, what to check.

## 3. Build

```bash
$PY $S/build.py edl.json                # sound, video, subtitles
$PY $S/build.py edl.json --only audio   # sound only - the video is not re-encoded
$PY $S/build.py edl.json --only audio --track video   # only the sound of the video - the mp3 is untouched
$PY $S/build.py edl.json --preview 60   # the first 60 seconds of video, for a check
$PY $S/shorts.py shorts.json            # vertical clips, if wanted
```

- `--only audio` without `--track` builds both tracks in `out/` and overwrites `<name>.mp3`. Once the episode is out, its mp3 is published, so rebuild the sound of the video with `--track video` (`--track mp3` - the mp3 only). Build progress is printed line by line: a background log can be read during the build, and nothing is lost if the build is stopped.
- Video codec: hardware H.264 on a Mac (`h264_videotoolbox`), NVENC with an NVIDIA GPU, otherwise `libx264`, which is slower (`X264_PRESET=veryfast` speeds it up at the cost of file size); `VIDEO_ENCODER` forces one (`scripts/video_codec.py`).
- Loudness: video -14 LUFS, mp3 -16 LUFS, true peak no higher than -1 dBTP. A two-pass `loudnorm` with peaks does not reach the target; `build.py` does a 70 Hz high-pass, an optional compressor, exact gain and a limiter. The compressor is applied only if it is in `audio_pre` in `edl.json`: by default the script applies only `highpass=f=70`; `examples/edl.example.json` has a gentle compressor. Limiters are `video_limit` 0.75 and `mp3_limit` 0.794; the script brings the gain to the target with repeated measurements, then measures the encoded file: a deviation over 0.3 dB gets one more pass with corrected gain (without it, files came out 0.4-0.7 dB below the target). If the true peak of the finished file is above -1 dBTP (`max_tp`), the sound is built again with a lower limiter: AAC throws away peaks above the limiter, and by how much depends on how its frames fall on the sound - a title card one second shorter changed the peak of the same speech from -1.14 to -0.70 dBTP.
- Joins: the pieces cross-fade over `xfade_ms` (default 40 ms, equal power). Half of the fade is taken from the cut material on each side, which `plan.py` has put at the quietest point, so the episode is exactly as long as before and the video does not drift. Before 1.3.0 every join was a 12 ms fade to zero and back: the room sound dropped out for a moment at every cut, and editors heard the cuts as "hard" ("chopped" at the start of an episode, where the teaser is cut from several pieces). `xfade_ms: 0` gives the old fades. Pieces that touch in the source are joined without any fade.
- The pause after the teaser (`card_sec` in the video, `mp3_gap_sec` in the mp3) is filled with the room sound of the recording itself (`room_tone`, default true): the quietest stretches of the source, joined in random order with short cross-fades. Digital silence between two stretches of a room is heard as a hole, even under the title music. `room_tone: false` gives silence.
- Title music is `card_music`: a stretch of a track up to the end of a musical phrase, 2 dB below the speech, laid in after the speech loudness is set; video and mp3 can have their own stretches (nested `video` and `mp3`) and their own pause (`mp3_gap_sec`). Claude can't hear the music: it picks the stretch by sound analysis and asks the host to listen to the first 20 seconds.
- Outro music is `outro_music` with the same keys as `card_music` (`file`, `start`, `end`, `fade_out_at` counted from `start`, `rel_db`, nested `video` and `mp3`): it starts after the last words and the 0.8 s fade of the speech, and the episode gets longer by the stretch (a whole number of frames). In the video the outro plays over `outro_card` (same keys as `card`) or, without it, over the title card. `timemap.json` keeps `outro_video` and `outro_mp3`, and `sync.py` leaves the outro out of its points. Ask the host to listen to the last 20 seconds too.
- Subtitle text corrections are `fixes` in `edl.json` (`[[regular expression, replacement], ...]`). Corrections without `^` and `$` apply to the word stream before it is split into subtitles, so a phrase that falls across two subtitles is replaced too; corrections with `^` or `$` apply to the text of one subtitle (for example, to drop a subtitle). `shorts.py` applies all corrections to the text of one subtitle.
- Video from a Zoom recording of two people side by side: each tile is cropped to 8:9, two 960x1080 halves and name labels; the Zoom layout changes, especially at the start of a recording, so each stretch gets its own rectangles (`zones`). Find layout changes over all frames of the stretch by the difference between neighbouring frames scaled down to 288x159 (above 12), not by one frame a minute: ten minutes of a recording can hold six layouts, two of them shorter than 1.5 seconds. `$PY $S/jumps.py source.mp4 <start> <duration>` finds candidates; `$PY $S/tiles.py source.mp4 <time> ...` measures tile rectangles; look at the frames with the Read tool. `jumps.py` reads frames in blocks, so check the whole conversation in one background run: an hour of recording takes about 4 minutes and 0.4 GB of memory.

## 4. After the build

- Checks: length of the mp3 and the video, loudness and peak of each file (a `loudnorm` measurement), number of video frames x 0.04 = length of the sound.
- The previous episode side by side: `compare_with` in `edl.json` (the path to its mp3) makes `build.py` print the loudness (LUFS) and the loudness range (LRA) of both files. A listener's "this episode is louder than the last one" is checked by these numbers first: two episodes at the same -16 LUFS can still sound different, from a wider loudness range or a brighter voice, and that is not a loudness target missed.
- Picture sync against the source: `$PY $S/sync.py edl.json out/<name>-16x9.mp4`. The script picks points itself (teaser, after every cut and layout change, evenly, the end) and compares the episode frame with the source crop at shifts of -2...+2 frames. You need 0 at every point with motion and exit code 0; "no motion" and "little motion" tell nothing. Frames x 0.04 does not catch a frame lost in the middle and added at the end; `sync.py` does. Self-test: the same check with a copy of `timemap.json` whose kept pieces are moved by one frame (`--timemap`) shows a one-frame shift at every point with motion in the main part.
- To fix only the sound of a finished video - a minute instead of 10-30 minutes of re-encoding the picture: `build.py edl.json --only audio --track video`, then `ffmpeg -i video.mp4 -i out/audio-video.m4a -map 0:v:0 -map 1:a:0 -c copy -movflags +faststart -shortest new.mp4`.
- Texts (outlines below): `description.md` with chapters and the books mentioned, `transcript.md`, `shorts.md`, timestamps from `timemap.json` and Whisper words, not by adding a difference to rounded minutes. The episode text with episode time is `$PY $S/text_out.py episode edl.json out/timemap.json episode-text.md`. If the title card changed length, shift timestamps in all texts (and on any page that shows them); by a whole number of seconds - by simple subtraction.
- Copy the json settings to `build/` in Git after every change (see "Versions").

## Episode files

- `editing.md`: a status line ("Prepared, not published"); the source (file, length, frame size, frame rate, sound); the boundaries of the conversation; a table of cuts (source time, episode time, seconds, what was cut and why); shortened pauses; "What I did not cut" with reasons; "What to check" (first item - listen to the first 20 seconds and the last 20 seconds of the mp3 and the video; then disputed passages, names and numbers with "[?]", cuts close to the meaning, the teaser); loudness and length numbers; the music; "Episode number" - where the number appears (title card, cover, mp3 tags, title, file names), so a renumbering can be rebuilt by the list; "How to rebuild".
- `description.md`: a suggested title, a short description, chapters with timestamps, books mentioned in the conversation and links to the guest's projects. A link that was not found is written as "link needed", never invented. The guest's role is taken from the task or from the guest notes, not made up.
- `shorts.md`, if there are clips: a hook title, timestamps, why this fragment, the text. A clip or teaser is a small finished scene with a turn: in an event (what was expected and what happened), in a thought (a paradox, a reversal of a habit), or in an argument (a thesis the guest defends against doubt). It starts with the event or the thesis, not with the backstory, and ends on the turn, not in the middle of an explanation. A fragment where nothing turns is an empty explanation (after Robert McKee's "Story" and Donald Maass's "The Fire in Fiction"). The hook title is a question or a statement about the point of the fragment: a topic stated before the text helps it stick (after Steven Pinker's "The Sense of Style"). Which clips to publish is the host's choice.
- `episode-text.md` in the working folder: the input for the formatted transcript (section 1).

## Traps

- The title card is a whole number of frames (at 25 fps 3.5 seconds is 87.5 frames): otherwise the picture after it drifts from the sound by half a frame. `-loop 1 -t 3.52` gives one frame less - set the length with `trim=end_frame=88`.
- `amix` needs `normalize=0`, otherwise speech gets twice as quiet; the music delay in `adelay` is given in samples (`S`).
- zsh: `$F:text` inside a filter string is read as a modifier - write `${F}`; `rm folder/*.jpg` with no matches is an error ("no matches found") - delete with `find folder -name '*.jpg' -delete`.
- zsh does not split a variable into words: run `regap.py ... $R` with places from the last line of `gaps.py` as `${=R}` or paste the line as is; otherwise all places go as one argument and fail with `could not convert string to float`.
- A cloud-synced folder that has not been downloaded gives files slowly (about 1.4 MB/s, 10 minutes for 874 MB): make sources available offline or copy them to a local disk first.
- Font files are settings (`layout.font`, `card.font_*`, `font` in `shorts.json`): if the brand fonts are not installed, labels fall back to whatever font file the settings name.
- The ffmpeg from `setup.sh` comes without `ffprobe`: measure length, loudness and frame count with `ffmpeg` itself.
- `build.py` puts `setpts` after `concat`: without it a frame was lost at the join after a short piece (a layout zone of 1.4 seconds), and the picture after the join ran one frame ahead of the sound. Still do the "frames x 0.04" check and `sync.py`.
- `shorts.py` reads the colors of the clip title plate from `title_text` and `title_plate` in `shorts.json` (ASS format `&HAABBGGRR`); without them it uses white text on a near-black plate.
- Whisper puts the start of the first word after a pause 0.06-0.28 s too early, into the silence; `plan.py` cuts that silence, and the word used to fall out of every piece. `text_out.py episode` and the `build.py` subtitles place a word after a pause in the words (>= 0.3 s) that starts no earlier than 0.4 s before a piece at the start of the piece, and in the teaser also take a word that starts up to 0.5 s before the piece and ends more than 0.2 s into it. `shorts.py` takes words as `s <= ws < e` without this rule: clip boundaries are set by hand, not by `plan.py`.

## Time

A 52-minute episode from a Zoom recording with one shared audio track, on a MacBook Air M1 with 8 GB: about an hour of Claude's work and an hour of machine time (copying the source from the cloud 10 minutes, Whisper 44 minutes, builds 45 minutes). A rebuild with a new title card - about 20 minutes of Claude and 25-35 minutes of machine time; sound only - about 15 minutes.
