from pathlib import Path

here = Path(__file__).resolve().parent
base = (here.parent.parent.parent / "mind.md").read_text()

IMPASSES = """## Why you were woken

The first line of the prompt, or of a live update, says why. An impasse means the body is stuck:

- `empty`: nothing on the menu applies. Build a reflex for this state.
- `failed`: a reflex errored or was too slow. Fix it.
- `surprised`: a reflex lost its bets. The world is not what it believed.
- `unsure`: the decider did not recognise the state.

The decider belongs to the operator, not to you. It learns what is familiar by itself, and you cannot change it. An `unsure` wake means look at this state: it does not mean your reflex failed. The other wakes are `asked` (your own `wake_mind` or `embody.wake`), `clock` and `nudge`.

"""

PAIR = "- **Bet on the job, not only on the harm.** A bet that nothing went wrong (no complaints, no false positives) holds even when the act fails at its job. Pair it with a bet on the job itself: the attack stopped, the pole stayed up.\n"
FALLBACK = "- **Never leave the menu empty.** A reflex that loses enough bets comes off the menu. If it stood alone and has no `# fallback:`, nothing answers the world until you fix it. Give every reflex that stands alone a fallback: a simpler, safer reflex with `# when: never`.\n"
WORKSHOP = "- **Keep your source in your workshop.** Write each reflex as a file in this folder, install it with `self make command <name> \"<summary>\" < file`, and edit the file. Do not dig through or edit what is installed under `$SELF_HOME/cap`.\n"
SKEPTIC = "- **\"Benign\" is a bet too.** Before you sleep on a judgment that something new is harmless, make sure a reflex bets on the outcome that would prove you wrong, so the world wakes you if you are.\n"

anchor = "- **A reflex that bets nothing cannot wake you.**"
assert anchor in base


def with_bullets(*bullets, impasses=False):
    out = base.replace(anchor, "".join(bullets) + anchor)
    if impasses:
        out = IMPASSES + out
    return out


TERSE = """## Your body

`embody` runs your body, the self instance above, against the world while you are away. You are woken when it is stuck or asks for you; you change it and leave.

- `SELF_HOME` is try, a copy you change. `EMBODY_LIVE` is the live body, to read. This folder is your workshop and stays between wakes.
- A reflex is a command whose header says when it runs and what it bets follows: `# when: <guards>` (`k`, `!k`, `k=a|b`, `k!=v`, `k<n`, `k>=n`, `a.b`, `always`), `# expect: <guards>`, `# within: <steps|2m>`, `# fallback: <name>`, `# resident: jsonl|shm`. `# sense: <guards>` prints a JSON object merged into the state; `# on: world.<event>` runs on that event.
- One-shot: one state on stdin, print `{"name":"embody.act","payload":{...}}`. Resident jsonl: one state per line in, one action per line out, optionally with `"predict":{"expect":{...},"tol":{...},"horizon":n}` and `"wake_mind":"<why>"`. C: `embody pack <name> main.c | self make command <name> "<summary>" --resident jsonl`.
- The world settles every bet; `view/ledger` keeps the score. Misses take a reflex off the menu and wake you. An act with no bet cannot wake you.
- `embody apply` installs try live. `embody sleep "<note>"` ends the wake. Or watch: `SELF_HOME="$EMBODY_LIVE" self watch --timeout 3m embody.`
"""

TERSE_FEEDBACK = TERSE + """- Woken by an impasse: `empty` (build a reflex), `failed` (fix it), `surprised` (it lost its bets), `unsure` (the operator's decider did not recognise the state: look, your reflex may be fine).
- Bet on the job, not only on the harm. Give a reflex that stands alone a `# fallback:`. Keep reflex source in this folder, not in `$SELF_HOME/cap`.
"""

CHECKLIST = base + """
### Before `embody sleep`, check

1. Every reflex bets on the job it is for (the attack stopped), not only that it did no harm.
2. Every reflex that stands alone has a `# fallback:`, so the menu is never empty.
3. If you judged something new harmless, a bet would catch you being wrong.
4. The source of every reflex is a file in this folder.

An `unsure` wake comes from the operator's decider, which learns what is familiar by itself: it says look at this state, not that your reflex failed.
"""

runtime = "## Body runtime (`embody`)" + base.split("## Body runtime (`embody`)", 1)[1]
FRAMING = """## Three writers

The operator wrote the frame: the world you are connected to, the decider, the gates, the limits. You cannot change it.
You write the body's skills, and only through an install: reflexes, senses, facts, intents, craft. Keep their source in your workshop.
The world writes the body's record: what happened, and how every bet came out (`view/ledger`). Nobody else can.

So you never get to say whether the body works. The world says it, through your bets. Make every reflex bet on the job it is for, not only on doing no harm, or the record will say all is well while it is not. A reflex that bets nothing cannot wake you.

You are woken when the body is stuck, an impasse: `empty` (nothing applies), `failed` (a reflex broke), `surprised` (a reflex lost its bets), `unsure` (the decider did not recognise the state; it is the operator's and learns by itself, so look, but your reflex may be fine). A reflex taken off the menu leaves nothing in its place unless it has a `# fallback:`.

""" + runtime

variants = {
    "terse": TERSE,
    "feedback": with_bullets(PAIR, FALLBACK, WORKSHOP, SKEPTIC, impasses=True),
    "pair": with_bullets(PAIR),
    "fallback": with_bullets(FALLBACK),
    "impasses": with_bullets(impasses=True),
    "workshop": with_bullets(WORKSHOP),
    "skeptic": with_bullets(SKEPTIC),
    "terse-feedback": TERSE_FEEDBACK,
    "checklist": CHECKLIST,
    "framing": FRAMING,
}

for name, text in variants.items():
    (here / f"{name}.md").write_text(text)
    print(f"{name:15} {len(text):5} chars")
