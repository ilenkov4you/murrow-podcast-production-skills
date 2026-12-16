# Show settings: template

The skill reads the show's settings from `show.md` in the podcast project (the root of the project or the folder with the episodes). If there is no such file, ask the host the questions below in one message and create it from this template. Fill in only what the host said; leave the rest as "not decided". The example values are made up.

```markdown
# <Show name>: show settings

Updated: <date>.

## Show
- Name: Acme Talks
- Host: <name as it is written in credits>; more about the host (for introductions and "Connection with the host"): <file or page, if any>
- What the show is about, in one sentence: conversations with people who make and sell books.
- Audience: language - English; countries - mostly the UK and the US; listeners from many cities, so a question must interest people outside the guest's city.

## Timing
- Conversation: 55 minutes. Slot in the calendar: 75 minutes.
- Source: the default of the podcast-guest-prep skill (the median length of conversational book shows with guests, which run from 43 to 95 minutes). Change it if your show runs shorter or longer.

## Regular segment
- Name: Five quick ones. Quick-fire: yes (the question check skips it as a block; mark its heading with [blitz]).
- What it is: five short questions about the guest's reading.
- Questions that need the guest to prepare (go into the guest document in advance): "Name three books on your subject that shaped your work."
- Other parts of every episode: <for example, a question about the guest's reading habits drawn from their posts>.

## Messages to guests
- Who sends: the host. The skill only drafts.
- Language and tone: <how the host writes to guests - first name or formal, short or detailed; a sample message if the host has one>.
- Sign-off: <name>.
- Recording tool: <Zoom, Riverside, a browser call...>; how the guest sends the backup recording from their phone: <a file through the messenger you use, a cloud link>.

## Risky topics for guests
- <For example: guests who live in a country where criticizing the authorities is risky - no questions that ask the guest to take a stand on pressure, censorship or the authorities of their country, even through a post they shared.>

## Where episode files live
- Episode folders: <for example, episodes/<NN-guest>/ in Git>; prep files - guest.md, run-sheet.md, for-guest.md in the episode folder.
- Earlier episodes and notes to search for the guest's name: <folders>.

## What worked
- <after each episode - which questions drew out stories and which fell flat>
```
