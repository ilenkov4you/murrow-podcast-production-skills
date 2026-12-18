# Messages and document for the guest: template

`for-guest.md` in the episode folder: drafts for the host to send. Claude does not send anything. The tone, language and sign-off come from the show settings (`show.md`, "Messages to guests"): write the way the host writes to people, not in the tone of a business letter. Address the guest the way the host said (first name or formally; in Russian "ты" or "вы" - the template below is on a first-name basis, switch it if the host is formal with the guest). Questions in this file follow `questions.md`; check the file with `check_questions.py --errors-only` before showing it to the host. The example values are made up.

## Order

- **The guest is not invited yet** - the first message is only the invitation: who the host is, why this guest, the topic in one line, roughly how long. No time, no questions, no preparation, no checklist yet.
- **After the guest has said yes** - the second message: time, link, the document with the questions and the recording checklist, and a line about topics the guest would rather not touch on.
- **Suggest sending the document two or three days before the recording**: the guest needs time to think, especially about the segment question that needs preparation (for example, three books).

```markdown
# For Jane Example

Status: drafts, not sent. The host sends them.

## Message 1 - invitation (only if Jane is not invited yet)

Hi Jane! I host Acme Talks, a podcast about people who make and sell books. I read your piece about turning down the cookbook that later sold well elsewhere and I'd love to talk with you about saying no as a publisher. It's an hour-long call on Zoom, recorded, at a time that suits you. Let me know if you're in.
<sign-off>

## Message 2 - after she has said yes

Thanks, Jane! Let's record on <date, time, time zone>, the link: <link>. Below is what we'll talk about and how to prepare in ten minutes. If there are topics you'd rather not touch on, tell me before the recording, and we'll leave them out.
<sign-off>

## Document for the guest

**Acme Talks with Jane Example.** <date, time, time zone>, about an hour, <tool>.

What we'll talk about:
- When you opened Acme Books with one bookcase, what did you expect, and what actually happened in the first year?
- When you turned down the cookbook, what won out: the list or the money?
- ...

At the end we have our regular segment, "Five quick ones". One question needs a little thinking in advance: name three books on your subject that shaped your work.

Before the call, please check a few things - it takes ten minutes:
- Update the <tool> app on your computer (the browser works too, but the app gives better sound and picture). No account needed.
- Wear headphones, wired or wireless - anything but the laptop speakers, so there is no echo.
- If you have an external microphone or a headset, use it. If not, headphones with a microphone are enough.
- Sit in a quiet room: close the windows and the door, turn off the air conditioner and notifications, put your phone on silent.
- Pick a small room with soft things in it - a sofa, curtains, a carpet, full bookshelves - rather than a kitchen or a bare room: bare walls give the echo that no editing removes later. Keep the microphone about a hand's width from your mouth, and don't tap the table it stands on.
- Face a window or a lamp, not with your back to it. Camera at eye level.
- If we talk in Zoom, keep its default microphone mode: Settings > Audio > Microphone modes > Noise removal, with background noise suppression on Auto. Turn on "Original sound for musicians" only if you wear headphones in a quiet room, and leave its Echo cancellation on.
- Connect by cable if you can, or sit close to the router. Close other apps and tabs.
- Plug your computer in.
- A backup recording: before we start, turn on the voice recorder on your phone and put it on the table 20-30 cm from you, microphone towards you. After the call, send me this file as a file, not as a voice message, <how: from the show settings>. If the internet fails, this recording saves the episode.
- At the start we'll clap our hands on camera one after the other: the editor aligns the recordings by the claps.

Talking over each other is fine, but taking turns is better. If you stumble, just pause and say the phrase again - we'll cut the extra.

Thank you!
<sign-off>
```

If the call runs in a browser tool without an app, the first item of the checklist is "Open the link in <a supported browser>; no account needed" instead of the app update.
