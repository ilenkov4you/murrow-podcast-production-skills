# Contributing to Murrow

Thanks for taking the time to make Murrow better. Bug reports, ideas and pull requests are all welcome.

## Report a bug

Open an issue with the **Bug report** form. Say which agent you use (Claude Code, GitHub Copilot, Gemini CLI or another), which skill failed and what you saw. Please leave private material out: guest names, transcripts, file paths and recordings.

## Suggest an idea

Use the **Idea** form and describe the episode or the step of your workflow where the skills fall short.

## Send a pull request

- Keep one change per pull request and say why it is needed.
- Skills are plain Markdown. Keep instructions short and try the change on a real recording before you send it.
- The smoke test in `.github/workflows/smoke.yml` runs on every pull request on Linux, Windows and macOS. To run it locally, install the environment with `sh skills/podcast-transcription/scripts/setup.sh`, then run `tests/smoke.py` with a short speech sample and `tests/offline.py`.

By contributing, you agree that your contribution is licensed under the MIT License of this repository.
