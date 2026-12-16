---
name: podcast-guest-prep
description: Prepare a podcast interview with a guest - research notes on the guest, a host run sheet with questions that draw out stories, a question check and a message to the guest. Use for "help me prepare for my interview with...", "research my guest" or "write questions for the guest". Not for editing (podcast-editing), transcripts (podcast-transcription) or release (podcast-release).
license: MIT
compatibility: Python 3.10+ for the question check, standard library only. Web search and page fetching for the research - without them the skill works from files the host gives. Subagents are optional.
---

# Podcast guest prep

From a guest's name to three files in the episode folder: guest notes (`guest.md`), the host's run sheet (`run-sheet.md`) and drafts for the guest (`for-guest.md` - a message and a document with the questions and a recording checklist). The material is collected by the `guest-researcher` agent (`agents/guest-researcher.md` in this plugin); the session asks the host, writes the files and checks the questions. The host sends everything to the guest: the skill only drafts.

Below `<skill>` is the folder of this SKILL.md (Claude Code fills it in as `${CLAUDE_SKILL_DIR}`; other agents give it when they load the skill) and `$S` is `<skill>/scripts`. Templates and the rules for questions are in `<skill>/references/`: `show.md`, `guest.md`, `run-sheet.md`, `for-guest.md`, `questions.md`.

## Before you start

- **Show settings.** Find `show.md` in the podcast project (the root of the project or the folder with the episodes). It holds the show's name, the regular segment, the timing, the tone of the host's messages, the country and language of the audience, risky topics for guests, and where episode files live. If there is no such file, ask the host the questions in `references/show.md` in the first message (next item) and create `show.md` from the template with the host's answers; what the host did not say stays "not decided". Don't invent the show's segment or tone.
- **The episode folder.** Search for the guest's name in the episode folders before creating one: episode numbers change, and a second folder for the same guest with another number gets lost. The folder layout is the one the editing uses (podcast-editing, "Before you start"): md files in Git, no media.
- **What the project already knows.** Search for the guest's name (in the Latin alphabet and in the guest's own script, if it differs), their company and their channels in the project's notes and in the folders of earlier episodes. Pass what you found to the researcher: a hint from an old note is often right, and a researcher that doesn't know about it may miss it.

## Questions to the host - right away, not at the end

All questions to the host go in the first message, before the research: an answer that arrives after the run sheet is written means rewriting it.

- **If the guest is not invited yet** (a candidate from a list, a reader who wrote in), the first question is whether to invite them at all, with "no" among the options. Ask about the recording time, how to address the guest and where to send the invitation only after a "yes".
- Then, in the same message (for a guest who is not invited yet - in the message after the host's "yes"):
  - the recording time and the tool;
  - how to address the guest - by first name or formally (in Russian "ты" or "вы");
  - how the host met the guest and why the host values them - for the introduction;
  - who introduces the host to the guest and through whom the messages go. Someone who passes messages is not the guest: the guest is the person the host confirmed, even if the messages go through someone else;
  - what the host is ready to talk about in the recording, and the host's own view on the topic, if it is not in the host's materials.
- Questions without options (time, how they met, why the host values the guest) go as text in the same first message as the questions with options. Ask them all at once, not one by one.
- Don't ask what the request or your sources already answer. A question about what the conversation covers comes with your recommendation as the first option: the host decides, but does not plan the episode for you.
- The answers go into all three files.

**Several guests in one task** (several candidates prepared at once): the common questions - which of them to invite, the format, the default form of address, remote or in person - are asked once by the session that hands out the work, in one message. The prep for each guest uses placeholders for these answers, gets them from that session and doesn't repeat the common questions: it asks only about its own guest.

## 1. Research

The `guest-researcher` agent collects the material in two parts that run in parallel, one agent per part:

- **"web"** - the guest's books and other work, their website, interviews and guest appearances on other podcasts over the last 12 months, the audience by platform (a number, what was measured, the platform and the date), YouTube numbers with `curl` without a browser;
- **"telegram"** - the guest's Telegram channel through its public feed `t.me/s/<channel>`, if the guest has one: career in their own words, views, recent posts. Skip this part if the guest has no channel.

The task for each agent names the guest (name, where they work, known channels and sites), the part, what the project already knows about the guest (previous section), the guest's country if known, the risky topics for guests from `show.md`, a temporary folder and the result file. The rules of the research - the web archive for a search result that now leads to a different page, a number with its platform and date, a fact in the source's own wording, no hooks on topics that are risky for the guest in their country - live in the agent: don't repeat them in the task. The agent writes facts with links and hooks for questions; it does not write questions.

- **No subagents** (GitHub Copilot CLI, Gemini CLI and other agents without them): read `agents/guest-researcher.md` in this plugin and do the two parts yourself, one after the other, each into its own file.
- **No web search or page fetching:** work with what the host gave as files (the guest's site saved as a page, posts, a bio, earlier interviews), say so in the first line of `guest.md` and in the message to the host, and put everything that needs the web into "Not checked".
- **Posts behind a login** (LinkedIn, Instagram, Threads and the like) are not open to the agent. If the host named such a platform ("look at her LinkedIn"), collect the posts in the host's browser where the session has one (in Claude Code, the Claude in Chrome extension), or ask the host to save the posts to a file, and pass the file to the agent.
- When you write the notes and the run sheet, don't write "not found" either about a search result that now leads to a different page without checking the web archive: the live page may have changed, and the archived copy may still hold the interview (the agent's rule "A search result that now leads to a different page").

## 2. Guest notes

`guest.md` from `references/guest.md`, from the agents' files and the host's answers: a summary; audience by platform with numbers and dates; career in the guest's own words; their work; what they said on the subject of the show's segment; views; recent posts; interviews and guest appearances over the last year; connection with the host; what to avoid; hooks for questions; what is not checked. Keep it short: the host reads it once before the recording. Every number with its platform and date, every quote with its date and link, the guest's current role with its source and date, as the agent wrote them.

- Who the guest did the main project with (co-founders, partners, family) goes into "Summary".
- A namesake - another company, magazine or event with the same or a similar name - gets a line "not to be confused with ..." with the source, and the two are never merged into one line as if they were the same.
- Painful business topics go into "Avoid" next to the personal ones: a deal that fell through, what became of a project after the guest left it. A topic in "Avoid" does not come back as a hook, a block or a reserve question.
- The run sheet takes facts only from the notes: a fact without a source in `guest.md` does not go into a question or a host's line.

## 3. Run sheet

`run-sheet.md` from `references/run-sheet.md`:

- key points before the recording;
- timing from `show.md`; by default, 55 minutes of conversation in a 75-minute slot, in line with the median length of conversational book shows with guests (they run 43 to 95 minutes); change it in `show.md` if your show runs shorter or longer;
- the opening;
- the guest's introduction, based on the host's answers about how they met and why the host values the guest;
- two or three blocks, each built around a debatable claim, with the host's own lines from their posts or notes, if there are any. The topic agreed on with the guest gets at least two blocks, about 40% of the conversation; a recent change in the guest's life (a new job, a move) gets a question about how it fits with that topic (`references/questions.md`, section 4);
- the show's regular segment from `show.md` (for a book show, a quick-fire round about books; other shows have their own), with `[blitz]` in its heading if it is a quick-fire round;
- the close, which comes back to the opening;
- reserve questions from the guest's posts;
- checklists for before and after the recording;
- anything still to be clarified with the host.

### Questions that draw out stories

The full rules with examples are in `references/questions.md`. In short:

- **No hypothetical questions** about an imagined choice or the future, in the run sheet or in the guest document: no "What would you do if...", "If you could...", "Imagine...", "Where do you see yourself...", in Russian "Что бы вы...", "Если бы...".
- **In every block except the quick-fire segment, at least one question about a choice the guest has already made between two good things** ("When you started the first shelves, what won out: ... or ...?", "What tipped it?") **or about the gap between what they expected and what happened** ("What did you expect, and what actually happened?"): character shows in a choice under pressure, while "Tell us about..." gets an opinion, not a story (Robert McKee, "Story").
- **Under each block's claim, write why each side has a point, one sentence each:** a claim where only one side is right leaves nothing to argue about (Donald Maass, "The Fire in Fiction").
- **Blocks by rising tension**, the most contentious one in the middle; the final question returns to the subject of the opening.
- **Self-check before the host sees the questions**, every question against four checks:
  - the guest's local context - no service, chain, law or habit that doesn't exist where the guest lives;
  - no questions that ask the guest to take a stand on topics that could put them at risk in their country (pressure, censorship, the authorities), even through someone else's post they shared;
  - every question is clear without context and not forced to fit a post;
  - the answer interests a listener outside the guest's city.

### The question check

Before showing anything to the host, run the script on the run sheet and on the guest document:

```bash
python3 -I $S/check_questions.py run-sheet.md
python3 -I $S/check_questions.py --errors-only for-guest.md
```

- `error` - a hypothetical question. There must be no "error" lines: rewrite it as a question about a choice already made or about what happened, and run the script again.
- `warning` - a block with questions, none of them about a choice already made or about expectation and result. Reread the block and add such a question; if the block already has one in other words, leave it - the script looks for words, not meaning.
- Blocks are the sections under markdown headings. The quick-fire segment is skipped if its heading has `[blitz]` (or "blitz", "lightning round", "rapid-fire", "quick-fire"); another name - `--skip "<regular expression>"`. Quotes of the guest's own words go in block quotes (`>`) or quotation marks, questions to the host between `<!-- check:skip -->` and `<!-- check:end -->`: the script does not check them.
- The script reads Russian and English. `python3 -I $S/check_questions.py --help` lists the options. It only reads files.

## 4. Message and document for the guest

`for-guest.md` from `references/for-guest.md`: the message to the guest (a draft, not sent) and a document with the questions and the recording checklist.

- The tone, language and sign-off are from `show.md`: write the way the host writes to people, not like a business letter. If `show.md` has no sample of the host's messages, ask the host for one.
- **If the guest is not invited yet, the first message is only the invitation.** The time, the document with the questions, preparation, arrangements and "topics you'd rather not touch on" go in the second message, after the guest has said yes.
- If the show's segment needs the guest to prepare (for a book show, "three books on your subject"), put its question into the guest document in advance, so the guest has time to think.
- The recording checklist is in the template: headphones, a quiet room, good lighting, a wired internet connection, a charger plugged in, a backup recording on the phone sent as a file, claps on camera so the editor can sync the tracks. From `show.md`, fill in the recording tool and how the guest sends the backup.
- **The host sends it.** Suggest sending the document two or three days before the recording: the guest needs time.

## 5. Showing the host

Show the host the three files and ask for feedback. In the same message:

- the open questions to the host from the run sheet ("To clarify with the host");
- what the research could not check (a platform behind a login, a namesake to rule out);
- when to send the document to the guest - two or three days before the recording.

## After the recording

- Write into `show.md`, section "What worked", which questions drew out stories and which fell flat: the rules for questions come from the host's feedback on run sheets, and only recordings show whether they hold for your show.
- Titles named in the show's segment (books, films, tools) go into the episode description (podcast-editing, `description.md`).

## Files

- `show.md` - show settings, one per podcast (`references/show.md`).
- `guest.md`, `run-sheet.md`, `for-guest.md` - in the episode folder, one set per guest (`references/guest.md`, `references/run-sheet.md`, `references/for-guest.md`).
- The researcher's files - in the temporary folder from its task; what matters goes into `guest.md`.
