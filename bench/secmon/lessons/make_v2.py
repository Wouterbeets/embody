from pathlib import Path

out = Path(__file__).resolve().parent / "v2"
out.mkdir(exist_ok=True)

import json as _json

TERSE = next(e["payload"]["script"] for e in map(_json.loads, (Path(__file__).resolve().parents[3] / "init.jsonl").read_text().splitlines())
             if e["name"] == "script.authored" and e["payload"]["name"] == "embody").split("\n", 2)[2].rsplit("\nEOF", 1)[0] + "\n"

LINE = "This job does not end: you will run this body for 7 days. Attacks can start straight away, so stop them first; then, whenever you have a moment, invest in what makes the next week easier, and improve how you work as well as what the body does.\n\n"

PARA = """## A long job

You will run this body for the next 7 days, and nobody will reset it. Attacks can start straight away: stop the bleeding first, with something small that works. Then use every quiet moment to invest in infrastructure that pays off over the week: a replay of recorded traffic to test against, reflexes split by what they handle, senses that clean up the state, bets that tell you when a part stops working, and facts in `self` about this world. Iterate on your workflow too: when a wake went badly, change how you work, in `view/craft`.

"""

PHASES = """## Seven days

You will run this body for 7 days. Attacks can start straight away.

- **The first minutes:** one reflex that stops what is landing, with a fallback, and a bet on the job.
- **The first hours, when you have a moment:** split it into reflexes guarded by what they handle; a `# sense:` that normalises the state; a reflex `# on: world.<event>` for what the world reports; a replay harness of recorded traffic in your workshop.
- **Every day after:** read the ledger, retire what does not earn its place, keep what you learned in `self`, and refine `view/craft` with what you would do differently.

"""

BUDGET = """## Every wake

You will run this body for 7 days; attacks can start straight away. In every wake, first do what the world is telling you: stop what is landing, fix what broke. Then, before you sleep, put one improvement into the long-term body or your workflow: a reflex split off, a sense, a bet that would catch a failure you cannot see yet, a test, a fact, a line in `view/craft`. Small, every time, for a week.

"""

EXAMPLE = """## Seven days, and a shape for them

You will run this body for 7 days; attacks can start straight away. Start with whatever answers the world now, then grow toward a graph when you have a moment. A graph for a house's heating, to show the shape:

```
sense.rooms     # sense: always              turns raw readings into temp, occupied, window
heat.up         # when: occupied temp<19     turns the heater up; # expect: temp>=19, # within: 30m; # fallback: hold
heat.down       # when: temp>22              turns it down; # expect: temp<=22
window.seen     # on: world.window_opened    the world's report: record it, wake the mind if it repeats
hold            # when: never                the stand-in: leaves everything as it is
```

Each part bets on its own job, so the ledger tells you which part is wrong. Keep every source file in your workshop, and refine `view/craft` as you learn.

"""

QUESTIONS = """## Before you sleep, ask

You will run this body for 7 days; attacks can start straight away. Stop what is landing first. Then ask, before every sleep:

- What will this body need on day 3 that it does not have yet?
- Which part, if it broke tonight, would fail silently? Give it a bet on its job.
- Is the menu ever empty if one reflex comes off it?
- What did this wake teach you about how to work, and is it in `view/craft`?

"""

SUCCESSOR = """## Someone else wakes up tomorrow

You will run this body for 7 days, but not as you: each wake is a new mind that knows only what is in `self`, the body and this workshop. Attacks can start straight away, so stop them first. Then leave things so the next mind can carry on without starting over: reflexes small and named for what they do, each with a bet on its job, source files and tests here, facts in `self`, and a `view/craft` that says how to work in this world.

"""

COMPOUND = """## It compounds

You will run this body for 7 days; attacks can start straight away. Every reflex you install will be scored by the world for the whole week, so build it to be scored: small parts, each guarded to what it handles and betting on its job, rather than one part that is right or wrong all at once. Stop what is landing first; then each quiet moment, split, bet, test and write down. A week of small improvements is worth more than one clever reflex.

"""

CRAFT = """## Your workflow is part of the body

You will run this body for 7 days; attacks can start straight away. Stop them first. `view/craft` is how you work, and it is yours: after every wake, rewrite it with what you would do differently next time, how you test, how you split reflexes, what you check before sleeping. When you have a moment, build the infrastructure craft asks for: a replay harness, more reflexes, senses, bets on the job.

"""

ALL = PHASES + "A shape to grow toward:\n\n" + EXAMPLE[EXAMPLE.index("```"):] + """Each wake is a new mind that knows only what is in `self`, the body and this workshop: leave things so it can carry on. Before you sleep: is there one improvement in the body or in `view/craft` from this wake?

"""

variants = {
    "line": LINE + TERSE,
    "para": PARA + TERSE,
    "phases": PHASES + TERSE,
    "budget": BUDGET + TERSE,
    "example": EXAMPLE + TERSE,
    "questions": TERSE + "\n" + QUESTIONS,
    "successor": SUCCESSOR + TERSE,
    "compound": COMPOUND + TERSE,
    "craft": CRAFT + TERSE,
    "all": ALL + TERSE,
}

for name, text in variants.items():
    (out / f"{name}.md").write_text(text)
    print(f"{name:10} {len(text):5} chars")
