#!/usr/bin/env python3
"""Check the questions in a podcast run sheet or a guest document, in English and Russian.

Why. Hypothetical questions ("What would you do if...", "Imagine...", "If you could...", Russian
"Что бы вы...", "Если бы...") get forecasts and opinions instead of stories. A conversation block
needs at least one question about a choice the guest has already made between two good things, or
about the gap between what they expected and what happened: character shows in a choice under
pressure (after Robert McKee's "Story"). The script looks for words, not meaning: every finding is
a reason to reread the question, not a verdict.

  python3 -I check_questions.py run-sheet.md
  python3 -I check_questions.py --errors-only for-guest.md
  python3 -I check_questions.py run-sheet.md --skip "five quick ones"

What counts as a question: a piece of a line that ends with "?". Not checked: headings, code
blocks, block quotes (lines starting with ">", where the guest's own words are quoted) and
regions between <!-- check:skip --> and <!-- check:end --> (for example, questions to the host).

What counts as a block: the lines under a markdown heading up to the next heading of any level.
Text before the first heading is not a block. A block with no questions is not checked.

Levels:
  error    a hypothetical question - an imagined choice or a forecast of the future. A polite
           request ("Could you tell us...", "Не могли бы вы рассказать...") is not one by itself.
  warning  a block with questions, none of them about a choice the guest already made or about
           expectation and result. The show's quick-fire segment is not a block for this check:
           put [blitz] or <!-- blitz --> into its heading, or match its heading with --skip.
           Headings with "blitz", "lightning round", "rapid-fire", "quick-fire" or "блиц" are
           skipped by default.

Output: one line per finding, "<file>:<line>: <level>: <rule>: <question>", and a summary line per
file. Exit code 1 if there is at least one error, 2 on a usage error, 0 otherwise. The script only
reads the files.
"""
import argparse
import re
import sys

I = re.IGNORECASE

# A polite request is not a hypothetical question: "Could you tell us...", "Не могли бы вы рассказать...".
REQUEST = re.compile(
    r"^\W*(could|can|would|will) you (please )?"
    r"(share|show|send|tell|walk|introduce|point|give|describe|remind|explain)\b"
    r"|^\W*(не\s+)?(могли бы (вы|ты)|мог(ла)? бы ты|можете|можешь|можно)\s+"
    r"(показать|рассказать|поделиться|прислать|напомнить|описать|объяснить)",
    I,
)

# (rule, patterns) - level "error"
ERRORS = [
    ("imagined choice - ask about a choice the guest already made", [
        r"\bбы\b",  # что бы вы, если бы, как бы вы, хотели бы, какие книги вы бы дали
        r"\bпредставь(те)?\b", r"\bвообрази(те)?\b", r"\bдопустим\b", r"\bпредположим\b",
        r"\bбудь у (вас|тебя)\b", r"\bокажись (вы|ты)\b", r"\bв идеальном мире\b", r"\bволшебн\w* палочк",
        r"\bwould you\b", r"\byou would\b", r"\bwhat would\b", r"\bhow would\b", r"\bwhich would\b",
        r"\bwho would\b", r"\bwhere would\b",
        r"\byou'd (be|do|choose|pick|say|want|like|go|have|need|change|tell|give|recommend|take|keep)\b",
        r"\bif you could\b", r"\bif you were\b", r"\bif you had to\b", r"\bwhat if\b",
        r"(?<!did you )(?<!did you ever )(?<!had you )\bimagine\b", r"\bsuppose\b", r"\bpretend\b",
        r"\bhypothetical", r"\bin an ideal world\b", r"\bmagic wand\b",
    ]),
    ("forecast of the future - ask about what has already happened", [
        r"\bгде (вы|ты) видите? себя\b",
        r"\bчерез (\d+|два|три|пять|десять|двадцать)\s+(года|лет)\b.*\b(будет|будете|будешь|станет|станете|станешь)\b",
        r"\bwhere do you see yourself\b", r"\bwill you ever\b",
        r"\bin (\d+|two|three|five|ten|twenty) years\b.*\b(will|going to)\b",
    ]),
]

# A question about a choice already made or about expectation and result - what a block needs.
STORY = [
    r"\bвыбрал", r"\bвыбирал", r"\bпредпоч(ли|ёл|ел|ла)\b", r"\bперевесил", r"\bвзял[оаи]? верх\b",
    r"\bотказал(ся|ась|ись)\b", r"\bпожертвовал", r"\bрешил(ся|ась|ись|и|а)?\b", r"\bрешени[еяю]\b",
    r"\bожидал", r"\bждал(и|а)?\b", r"\bрассчитывал", r"\bнадеял", r"\bна самом деле\b", r"\bоказалось\b",
    r"\bудивил", r"\bпредставлял(и|а)?\b",
    r"\bchose\b", r"\bchosen\b", r"\bpicked\b", r"\bdecided\b", r"\bdecision\b", r"\bgave up\b",
    r"\bturned down\b", r"\bwon out\b", r"\btipped\b", r"\bsacrific", r"\bwalked away\b", r"\bsaid no\b",
    r"\btrade-?off\b", r"\bdid you expect\b", r"\bexpected\b", r"\bexpecting\b", r"\bhoped\b",
    r"\bthought (it|you|they|this|that|the)\b", r"\bactually happened\b", r"\bturned out\b",
    r"\bin reality\b", r"\bsurpris", r"\bdid you (ever )?imagine\b",
]

DEFAULT_SKIP = r"\b(blitz|lightning round|rapid[- ]fire|quick[- ]fire)\b|блиц"
LABEL = re.compile(r"\[blitz\]|<!--\s*blitz\s*-->", I)
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
QUOTE = re.compile(r"^\s*>")
SKIP_START = re.compile(r"<!--\s*check:skip\s*-->", I)
SKIP_END = re.compile(r"<!--\s*check:end\s*-->", I)
MD = re.compile(r"\*\*|__|`|^\s*[-*+]\s+(\[[ xX]\]\s+)?|^\s*\d+[.)]\s+")


QUOTED = re.compile("«[^»]*»|“[^”]*”|\"[^\"]*\"")


def questions(line):
    """Questions in a line: pieces of text that end with "?".

    For each piece - the piece as written, to print, and the piece without quoted words, to check:
    "Imagine you had no shop. Who are your readers?" is a hypothetical question, while
    "In March you wrote «I would never sell». When you sold the shop, what won out?" is not.
    """
    text = MD.sub("", line.replace("’", "'")).strip()
    out = []
    for raw in re.findall(r"[^?]*\?", text):
        piece = raw.strip(" «»\"—-")
        if len(piece) > 3:
            out.append((piece, QUOTED.sub(" ", raw).strip(" «»\"—-")))
    return out


def first_hit(patterns, text):
    for p in patterns:
        m = p.search(text)
        if m:
            return m.group(0)
    return None


def check(path, skip_res, errors_only):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as e:
        print(f"{path}: cannot read: {e.strerror}", file=sys.stderr)
        return None
    errors = [(name, [re.compile(p, I) for p in pats]) for name, pats in ERRORS]
    story = [re.compile(p, I) for p in STORY]
    found = []          # (line, level, rule, text)
    blocks = []         # dicts: line, title, skip, questions, story
    block = None
    fence = skip = False
    n_q = 0
    for no, line in enumerate(lines, 1):
        if FENCE.match(line):
            fence = not fence
            continue
        if fence:
            continue
        if SKIP_START.search(line):
            skip = True
        if skip:
            if SKIP_END.search(line):
                skip = False
            continue
        h = HEADING.match(line)
        if h:
            title = h.group(2)
            plain = LABEL.sub("", title).strip()
            skipped = bool(LABEL.search(title)) or any(r.search(plain) for r in skip_res)
            block = {"line": no, "title": plain, "skip": skipped, "questions": 0, "story": False}
            blocks.append(block)
            continue
        if QUOTE.match(line) or "?" not in line:
            continue
        for q, piece in questions(line):
            n_q += 1
            rest = REQUEST.sub("", piece, count=1)
            bad = False
            for name, pats in errors:
                hit = first_hit(pats, rest)
                if hit:
                    found.append((no, "error", f'{name} ("{hit}")', q))
                    bad = True
                    break
            if block is not None:
                block["questions"] += 1
                if not bad and first_hit(story, piece):
                    block["story"] = True
    checked = [b for b in blocks if b["questions"] and not b["skip"]]
    if not errors_only:
        for b in checked:
            if not b["story"]:
                found.append((b["line"], "warning",
                              "block without a question about a choice the guest already made "
                              "or about what they expected and what happened",
                              f'"{b["title"]}", {b["questions"]} question(s)'))
    found.sort(key=lambda f: f[0])
    for no, level, rule, text in found:
        text = re.sub(r"\s+", " ", text)
        print(f"{path}:{no}: {level}: {rule}: {text[:200]}")
    n_err = sum(1 for f in found if f[1] == "error")
    n_warn = sum(1 for f in found if f[1] == "warning")
    blocks_note = "block check off" if errors_only else f"{len(checked)} block(s) checked"
    print(f"{path}: {n_q} question(s), {blocks_note}, {n_err} error(s), {n_warn} warning(s)")
    return n_err


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Cyrillic titles and questions on Windows, where a pipe is cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(
        prog="check_questions.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", metavar="file.md", help="run sheet, guest document or any markdown file")
    ap.add_argument("--errors-only", action="store_true",
                    help="print only errors, skip the block check (for the guest document)")
    ap.add_argument("--skip", action="append", default=[], metavar="REGEX",
                    help="a heading matching this regular expression is not a block for the check "
                         "(repeatable; the quick-fire segment of your show)")
    ap.add_argument("--no-default-skip", action="store_true",
                    help="do not skip headings with blitz, lightning round, rapid-fire, quick-fire, блиц")
    a = ap.parse_args(argv)
    try:
        skip_res = [re.compile(p, I) for p in a.skip]
    except re.error as e:
        print(f"--skip: bad regular expression: {e}", file=sys.stderr)
        return 2
    if not a.no_default_skip:
        skip_res.append(re.compile(DEFAULT_SKIP, I))
    total, failed = 0, False
    for f in a.files:
        n = check(f, skip_res, a.errors_only)
        if n is None:
            failed = True
        else:
            total += n
    if failed:
        return 2
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
