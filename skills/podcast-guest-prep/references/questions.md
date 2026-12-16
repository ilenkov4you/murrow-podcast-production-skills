# Questions that draw out stories

Rules for the questions in the run sheet (`run-sheet.md`) and in the guest document (`for-guest.md`). They grew out of a host's feedback on real run sheets: each rule below is something a host crossed out or sent back. The script `scripts/check_questions.py` catches the first two rules by words; the rest is a self-check before the host sees the questions.

## 1. No hypothetical questions

No questions about an imagined choice or the future - not in the run sheet, not in the guest document. "What would you do if...", "If you could...", "Imagine...", "Where do you see yourself in ten years?", in Russian "Что бы вы...", "Если бы...", "Какие книги вы бы дали...". A hypothetical question gets a forecast or an opinion the guest makes up on the spot; a question about what already happened gets a story. A host's comment on a run sheet full of them: "no more of these lame would-questions".

| Instead of | Ask |
|---|---|
| What would you do if you opened the shop again today? | When you opened the second shop, what did you do differently from the first one, and why? |
| If you could publish only one kind of book, which would it be? | When you dropped the poetry list in your third year, what won out: the money or the readers you already had? |
| Where do you see Acme Books in ten years? | What did you expect from the first five years, and what actually happened? |
| Imagine a reader who has never heard of you. What do you tell them? | Who was the last reader who found you by chance, and how did they find you? |

A polite request is not a hypothetical question: "Could you tell us how the first shop started?" is fine. The guest's own words in a quote are not checked either: put them in a block quote (`>`) or in quotation marks inside the question.

Before showing the run sheet and the guest document to the host, run the script on both; there must be no "error" lines:

```bash
python3 -I <skill>/scripts/check_questions.py run-sheet.md
python3 -I <skill>/scripts/check_questions.py --errors-only for-guest.md
```

## 2. A choice already made, or expectation and result, in every block

In every block of the conversation except the show's quick-fire segment, at least one question is about:

- a choice that the guest has already made between two good things: "When you started the first shelves, what won out: new releases or the books you loved?", "What tipped it?";
- or the gap between what the guest expected and what happened: "What did you expect from the first print run, and what actually happened?".

Character shows in a choice made under pressure; "Tell us about..." gets an opinion, not a story (Robert McKee, "Story"). The script warns about a block where no question has such words. Mark the quick-fire segment's heading with `[blitz]`, or pass its name with `--skip`, so the script does not check it as a block.

## 3. A debatable claim with two sides that both have a point

Each block stands on a claim that can be argued. Under the claim, write in one sentence each why one side has a point and why the other side has a point. A claim where only one side is right leaves nothing to argue about and ends in agreement (Donald Maass, "The Fire in Fiction").

> Claim: a small press should turn down most of the manuscripts it gets.
> Right for: every "no" keeps the list coherent and the budget alive.
> Right against: the book that makes a small press is often the one nobody else would take.

## 4. What the blocks are about, and their order

- **The topic agreed on with the guest gets most of the conversation.** If the invitation named a topic (a project, a book, a company), give it at least two blocks, about 40% of the conversation, and let the opening or the close touch on it; the guest's other work fits around it, not next to it as an equal. A real case: the invitation named the guest's bookshop, the run sheet gave the shop one block of three, and the host wrote: "too little about the shop, though it interests me most, and that is what we agreed to talk about".
- **A recent change in the guest's life** - a new job, a move, a second project - gets a question about how it fits with the main topic ("You took the new job in the summer: how do you combine it with the shop?"), not just a reserve question or an open question to the host. A real case: the host swapped a block for one about the guest's new job and asked to add how she manages to combine the two.
- Blocks go by rising tension: the most contentious one in the middle, not at the start and not at the end.
- The final question returns to the subject of the opening: the conversation closes the circle (after Robert McKee, "Story").

## 5. Self-check before the host sees the questions

Read every question once more against four checks. Each comes from a host's comment on a real run sheet.

- **The guest's local context.** A question must not assume a service, a shop chain, a law or a habit that does not exist where the guest lives. The researcher writes the guest's city and country; check every brand and institution in the questions against them. A real case: a question mentioned a delivery service that does not operate in the guest's city, and the host had to point it out.
- **Nothing dangerous for the guest in their country.** No questions that ask the guest to take a stand on pressure, censorship or the authorities of their country, even through someone else's post they shared. Which topics are risky for your guests is in the show settings (`show.md`, "Risky topics for guests"). A real case: a question about "pressure from all sides" grew out of a repost about a closed bookshop; the host struck it as potentially dangerous for the guest.
- **Clear without context, not forced to fit a post.** Every question makes sense to a listener who has not read the guest's posts, and the question follows from the subject, not from a post Claude wanted to use. The host's comments on such questions: "this question is a stretch", "and what is this about?".
- **Interesting beyond the guest's city.** A listener in another city or country should care about the answer. A real case: a question about one local shop's news was "fine if this were a huge chain, but nobody outside the city will care".

## 6. After the recording

These rules come from the host's feedback on run sheets, not from recordings. After each episode, write down which questions drew out stories and which fell flat (in `show.md`, section "What worked"): over a few episodes that tells you which rules hold for your show.
