# claude-podcast-editor

Claude Code skills and an agent that edit a podcast episode recorded in Zoom: a Whisper transcript with word timestamps, cuts planned by reading the text, an mp3 at broadcast loudness, and, if you want them, a 16:9 video, subtitles and vertical clips. Plus free local transcription of any podcast or talk on a Mac.

## What problem it solves

Editing a conversation podcast by hand means listening to the whole recording in an audio editor, marking slips and pauses, setting loudness, laying in the music, exporting, and doing it all again when something changes. Here Claude does the mechanics from text:

- cuts are decided by reading the transcript, each with a reason, and every cut boundary is moved to the quietest point nearby;
- the build is a script driven by a json "recipe", so a change of music, title card or a returned piece is a rebuild in minutes, and every version of the episode can be rebuilt from Git;
- the checks a human tends to skip are scripted: lost speech in the transcript, loudness and true peak of each file, picture-to-sound sync after every cut.

The human keeps the decisions: format, music, disputed cuts. Claude writes them into a "What to check" list instead of deciding.

It is used to produce the Russian-language book podcast "Fabrika Knig" (https://fabrikaknig.com).

## What's inside

```
.claude/
  skills/
    podcast-editing/          the editing procedure (SKILL.md) and its scripts
      scripts/
        trw.py                Whisper transcript with word timestamps
        gaps.py               finds speech Whisper lost after long pauses
        regap.py              re-transcribes those places and patches the words in
        text_out.py           conversation as text: in source time (to read) or in episode time (for the transcript)
        plan.py               cut plan (plan.json) -> kept pieces, boundaries snapped to silence, long pauses shortened
        build.py              mp3, 16:9 video, .srt subtitles, timemap.json from edl.json
        shorts.py             vertical 9:16 clips with burned-in subtitles and a hook title
        jumps.py              finds Zoom layout changes over every frame
        tiles.py              measures Zoom tile rectangles in a frame
        sync.py               checks picture-to-sound sync of the finished video against the source
      examples/               filled-in plan.json, edl.json and shorts.json (all names and paths are placeholders)
    podcast-transcription/    download, transcribe, check and format any podcast or talk
      scripts/
        setup.sh              installs mlx-whisper, yt-dlp and ffmpeg into ~/.local/whisper-env
        fetch.sh              downloads audio from YouTube, a podcast page or a direct link
        run.sh, queue.sh      background transcription queue that survives the end of a Claude session
        status.sh, wait.sh    progress and a wait for background notification
        tr.py                 transcribes one file (phrase timestamps)
        check.py              finds loops, gaps, wrong language and hallucinated phrases
        paragraphs.py         joins a raw transcript into readable paragraphs
        timecodes.py          snaps the timestamps of a formatted transcript to the recording
  agents/
    podcast-editor.md         runs the editing mechanics of one episode in the background
```

How the editing goes:

1. `trw.py` -> `words.json`; `gaps.py` and `regap.py` -> `words-final.json` with lost speech restored.
2. Claude reads the conversation (`text_out.py source`) and writes `plan.json`: start, end and every cut with a reason. `plan.py` turns it into the list of kept pieces in `edl.json`.
3. `build.py` builds the mp3 (and the video, subtitles and `timemap.json`); `shorts.py` builds the clips.
4. Checks: length, loudness and peak of each file, frame count, `sync.py`. Texts: `editing.md` (cut table and "What to check"), `description.md` with chapters, `shorts.md`, `episode-text.md` for the formatted transcript.

## How to install

1. Copy `.claude/skills/podcast-editing` and `.claude/skills/podcast-transcription` into the `.claude/skills/` folder of your project (or of `~/.claude/` to have them in every project).
2. Copy `.claude/agents/podcast-editor.md` into `.claude/agents/` the same way. The skill works without the agent too; the agent keeps hours of Whisper and ffmpeg output out of your main session.
3. Install the environment once: `sh .claude/skills/podcast-transcription/scripts/setup.sh`. The first transcription downloads the Whisper model (about 1.5 GB).

There are no hooks to install.

Then ask Claude Code, for example: "Edit episode 3. Source ~/Movies/my-podcast/03-jane/zoom.mp4, the conversation starts at 2:05. Format: audio and video, plus three vertical clips. Language: en. Names for Whisper: Jane Example, Acme Books, The Paper Garden. Title card ~/Movies/my-podcast/brand/card-03.png, music ~/Movies/my-podcast/brand/theme.mp3."

## What you need

- A Mac with Apple Silicon (M1 or later). Transcription uses mlx-whisper, the video encoder is `h264_videotoolbox`, and long jobs are kept alive with `caffeinate`. A MacBook Air M1 with 8 GB of memory is enough.
- `python3` to bootstrap. `setup.sh` installs uv, Python 3.12, mlx-whisper, yt-dlp and an ffmpeg build from imageio-ffmpeg (with libass, freetype and libmp3lame) into `~/.local/whisper-env`, no Homebrew needed. To use your own ffmpeg instead, set the `FFMPEG` environment variable; it needs libmp3lame, libass, freetype and VideoToolbox.
- Claude Code.
- Font files (.ttf or .otf) for name labels, the text title card and clip subtitles; their paths are settings.
- Disk space for the source recording and the builds (an hour of 1080p Zoom video plus builds is a few GB).

Settings: the transcription language is `--lang <code>` or the `WHISPER_LANG` environment variable (without it Whisper detects the language); `plan.json`, `edl.json` and `shorts.json` are described in the header of each script and in `examples/`.

## Limitations

- macOS on Apple Silicon only.
- The video layout is fixed: a Zoom recording of two people side by side, each tile cropped to 8:9 for the 16:9 video and to 9:8 for vertical clips stacked on top of each other. One speaker or three and more need changes in `build.py` and `shorts.py`.
- One shared audio track: speakers are not separated, and audio processing is a high-pass filter, an optional compressor, loudness and a limiter, without noise reduction.
- Video is 25 fps; loudness targets are -16 LUFS for the mp3 and -14 LUFS for the video, set in the code.
- Claude can't hear the result: the music, the joins and disputed cuts need a human listen, and the skill always asks for one.
- The built-in list of phrases Whisper hallucinates over silence is English; for other languages add your own with `check.py --phrases` (a ready list for Russian: `.claude/skills/podcast-transcription/hallucinations-ru.txt`).
- Download audio only from sources you have the right to use.

Built with Claude Code by Dmitrii Ilenkov — https://ilenkov.com

## License

MIT, see [LICENSE](LICENSE). mlx-whisper, yt-dlp and ffmpeg are installed separately by `setup.sh` under their own licenses and are not part of this repository.
