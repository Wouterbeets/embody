# TODO: one framing for the whole stack

Written 4 December 2026, after reading `self`, `self-autonomous-agent`, `emera` and this repository side by side. The code is ahead of the words: the README explains the loop in three vocabularies at once. This page says what the framing is, what makes the stack its own, and what to change to get there.

## The framing

**One atom.** Everything here is a conditional bet: in a situation like this, do that, and stake that this follows.

| | the situation | the act | the stake |
|---|---|---|---|
| a reflex in `embody` | `# when:` | `embody.act` | `# expect:`, `predict` |
| an organism in `emera` | the pattern it recognises | the label it leans toward | the energy it puts on it |
| a belief in `saa` | the guard | the reflex | `expect`, `menu`, `within` |

`self` holds the halves before they were joined: a command acts, a view reads.

**One goal.** Cross as much of the world as possible without waking the mind. `emera` calls it energy per distance, the `saa` paper writes it as least latency under a bounded surprise rate, and `embody` counts the times its mind chose to sleep. Understanding shows as how rarely thinking is needed.

**One shape, at every scale.** A claim, settled against something its maker cannot write.

| scale | the claim | settled against |
|---|---|---|
| a tick | `expect`, `predict` | what the world does next |
| a change | the candidate | the operator's gates |
| a session | an intent | the evidence it is closed with |
| a generation | an account given | the instance that learns it, under its own key |

This is why the stack feels fractal: it is the same move four times. Name it once, then list the scales. Do not name each level separately.

**Three writers.** The boundaries are drawn by who writes what, not by where the skin is.

| what | written by |
|---|---|
| The frame: which `world`, which `mind`, `gate/`, `limits.json`, `off` | the operator |
| The body's skills: reflexes, senses, facts, intents, craft | the mind, and only through an install |
| The body's record: `world.*` and `embody.*` events, `view/ledger` | the world, through the loop |

Nobody in that table writes the world. It can only be bet on. That is why a robot's motors are world and a shell script is body.

Nobody writes the mind either. It is whoever wakes up in the body: it reads what is there, changes the skills, and leaves. A better model can take its place and nothing is lost.

**Four repositories.**

- `self` is the body without time. Memory, skills and wants in one log, which moves only when a mind visits.
- `embody` is the pulse. It keeps the body in contact with a world while no mind is there, and adds little else: headers in comments, two views, events.
- `self-autonomous-agent` is the first draft of the pulse, in the words of a JIT compiler. What it calls the body, `embody` calls the world.
- `emera` is the same economy with no author: rules that stake energy and live or die by it. Its place here is a decider that is grown, not written (see below).

## What makes it its own

The shape is old, and the lineage is worth naming:

- **Soar.** When the rules do not settle what to do, that is an impasse; deliberation resolves it and the result is compiled into a new rule.
- **Three-layer robot architectures (Gat) and subsumption (Brooks).** A fast reactive layer, and a slow deliberator kept off the control loop.
- **Learning classifier systems (Holland; Wilson's XCS).** Condition-action rules that carry a prediction, are kept for how accurate that prediction is, and are created when nothing matches. The closest ancestor of both the ledger and `emera`.
- **Predictive processing.** Surprise weighted by how much the prediction was trusted: the bits formula in the ledger.
- **Tracing JITs.** Run the fast path, guard its assumptions, fall back when one breaks.

What is not in that lineage, as far as we know, is this combination:

1. **The author is open-ended.** The classical systems learn rules in a fixed rule language. Here the rule-writer is a model that writes whole programs, down to compiled C that answers in microseconds.
2. **The substrate is one log a person can read.** Skills, memory, wants and the record of what the world did are events in the same append-only file. The body is rebuilt from it, and handed on as an account in which nothing runnable travels.
3. **The mind is off the loop and replaceable.** It cannot write the record it is judged by, and the body does not depend on which model wakes up in it.
4. **Trust is earned in the world.** Every act can carry a bet. The ledger, not the author, decides what stays on the menu.
5. **It is small.** About 5,700 lines of Go for `self` and `embody` together, tests aside.

## To do: the words

- [x] Rewrite "Three words" in the README around the three writers. Give the record its own row.
- [x] Say once that the `world` executable is not the world. It is the agent's slice of it: what can be sensed and what can be done. `worlds/subjects` is the case that shows it, since it runs views and commands that live in the body.
- [x] Give the workshop (`work/`) a sentence. It is a bench, not memory: what a later mind needs goes into `self`.
- [x] Give `decide` an owner. The README lists it in the folder and assigns it to no one. Proposed: it belongs to the record half of the body. It reads the whole state and the ledger, and no install changes it.
- [x] One vocabulary. Words of a body for the parts (world, body, mind, reflex, sense, wake, sleep). Words of a wager for trust (bet, kept, missed, unbet, precision, surprise). Take the JIT words out of the prose: "deopts" at README.md:123 and mind.md:20 and :33 becomes "taken off the menu". Decide whether the event `embody.deopt` is renamed too; the benches under `bench/` read it.
- [x] One word for the mind being woken because the body is stuck. Proposed: impasse. Three kinds exist today: nothing applies (empty menu), what applied failed, what applied lost its bets. The other wakes are not impasses: the body asks, the clock, a nudge from outside.
- [x] Put the table of scales in the README, and cut the places that explain each level on its own.
- [x] In `self-autonomous-agent`, note in the README and the paper that "body" there means "world" here.

## To do: the mechanism

- [x] **Let `decide` abstain.** Today an answer that is not on the menu falls back to the best record without a trace. Let it say "I do not recognise this", and count that as surprise that can wake the mind. `saa` had this as `unsure`; it was lost on the way here. It is a fourth kind of impasse: several apply and nothing can choose.
- [x] **Surprise where nobody bet**, in part. The bench's novelty decider (`run_live.py --decide novelty`) abstains on state shapes it has seen fewer than 3 times, and caught every schema drift in the secmon runs. Phase 1 below keeps it without `decide`.
- [x] **A reflex with no fallback is never taken off the menu.** It is held (`embody.held`) and the mind is woken once.
- [x] **A wrapped act is a failed reflex.** An `embody.act` payload carrying `acts` is refused, and the mind is woken with impasse `failed`.
- [x] **embody tells the mind nothing the body does not hold.** `mind.md` is gone from the code: a new body is seeded from `init.jsonl` (`view/embody`, `view/craft`), the operator's or embody's own.

## Plan: a reflex proposes, the loop chooses

Written 4 December 2026 after the secmon prompt batches, and revised the same day after a review by Fable. The runs are under `bench/secmon/results/` on Wouter's machine, which git ignores, so the findings below are the record. The score there only tells us so much; the batches were for judging the shape of the setup.

What the batches showed:

- Minds build one `when: always` reflex that does everything, so the ledger has one row and nothing is ever chosen.
- Every run that built a graph scored worst, for one reason. In `v2b-compound` (one reflex per `src`, plus a catch-all `calm`), and in `v2c-all`, `v2c-compound` and `v2c-para` (with `allow`, `allow_rest`), the `when: always` catch-all sorted first by name and won about 5,900 of 6,000 states. The specialists almost never ran.
- A reflex runs only when it is chosen, so a per-source reflex never sees the other sources. Spotting an attack that crosses sources (a session hijack runs across auth, http and db) then needs one reflex that sees everything. That makes the monolith the rational design, as much as habit does.
- The mind saw a breach "while only calm ran" and added another specialist. The ledger lists only reflexes that ran, so "applied a thousand times, chosen never" cannot be seen.
- Bets are mostly on harm (`vip_complaints=0`) or absent. Where a mind bet on the job, the world's counters are global, so one part's bet was lost over another part's failure, and the mind removed it.
- Opus understood the world better (it solved epoch 3 and fixed its own bets) but lost its first minutes: its first bet was too precise, the reflex came off the menu 16 s after install, and nothing stood in. The hold rule above is the answer to that.
- Three of ten minds built graphs once the contract came from the body's own brief (`v2c`), against one of ten before (`v2b`).

### The design

A reflex proposes; the loop chooses. Every reflex reads every state and proposes its acts, how much it wants them to run, and what it expects to follow. The loop runs the proposal with the highest `want × trust`. Want is what the outcome is worth, and it is the mind's. Trust is how often the reflex gets it, and it is the world's. Only the chosen reflex's acts reach the world, and only its expectation is owed.

- Want is in [0, 1] and means purpose only. 0 means "not me". Applicability is `# when:` or a want of 0; confidence is trust. A detour that moves away from the goal for a while is not punished, because the want is the mind's call, not a distance to the goal.
- Every reflex is told which proposal was chosen.
- The reflex in control keeps it unless it is beaten by a margin, so two near-equal reflexes do not flip every state. A swap to the fallback on surprise overrides that.
- An expectation whose reflex was outscored before it settled is void, not missed. One that missed and caused its own swap counts.
- An expectation that already holds when it is made earns nothing when kept; when missed, it wakes the mind and does not move trust. Harm and persistence bets ("the pole stays upright") become alarms; bets on a change earn trust.
- A reflex comes off the menu only when a fallback can stand in (the hold rule, already in).
- One expectation format, carrying what headers carry today: guard strings (`k`, `!k`, `k=a|b`, inequalities, nested keys), durations, subjects, and numeric tolerances. Otherwise both forms stay forever.
- `decide` stays the operator's and changes job: from picking a reflex to trusting proposals. It may give a trust per proposal for this state, or abstain. It keeps the settled feed, and the novelty check stays there, on the record side: the mind cannot edit its own alarm.

### Step 1: show the choice

- [x] `embody.scored` and `view/ledger` give each reflex `wanted` (it was on the menu: its guards held) and `chosen`, next to kept, missed and unbet.
- [x] An expectation that already holds when it is made (a header `# expect:` whose guards hold on that state, or a `predict` whose fields are already within tolerance) earns nothing when kept. When missed it still adds surprise and wakes the mind, but does not move precision.
- Done when tests show a `when: always` catch-all and a specialist reading "specialist: wanted N, chosen 0" off the ledger, and a kept `# expect:` that already held leaving precision where it was.

### Step 2: a static want, tested where the idea failed

- [x] A `# want: <0..1>` header, 1 when absent. When several reflexes apply, the loop picks the highest `want × trust` (trust is today's precision); the reflex in control keeps it unless beaten by a margin; the name breaks only exact ties. `decide`, when there is one, still picks as today.
- [x] Replay `v2b-compound` with the mind off: copy its body from `bench/secmon/results/20261204T120146Z-live0-night20m-v2b-compound-embody-claude-eu.anthropic.claude-sonnet-5-5/work/agent`, give `calm` `# want: 0.1` and the specialists `# want: 0.9`, and run it against the same world (seed 101) with `off-mind`. Compare breaches and the ledger with the original run.
- Done when the specialists are chosen on their sources and the ledger shows it.
- Replayed 4 December 2026 (seed 101, 20 min, mind off, no `decide`). The body as it was reproduced the trap: `calm` chose all 5,999 states, every attack landed, score -1150, as in the original. With `calm` at `# want: 0.1` and the specialists at 0.9 the same reflexes scored +1285: breaches 0, 1, 2, 4 per epoch against 17, 7, 7, 15, 10 false blocks in epochs 3 and 4, and `calm` read wanted 5,999, chosen 0. `sqli` kept control at precision 0.62, as its want carried it over the catch-all. `sshflood` tied `sshbrute` on want and precision and never ran: equal specialists still split by name.

### Step 3: a reflex proposes

- [x] Every reflex reads every state; `# when:` stays as a free prefilter, so a forked reflex is not run for a state it cannot want. A reply is `{"want", "acts", "expect", "wake_mind"}`. Only the chosen reflex's acts are delivered, and every reflex is told which one was chosen.
- [x] One expectation format; `# expect:`, `# within:` and `predict` map onto it. A reflex in today's form keeps working.
- [x] Void expectations of a reflex that was outscored.
- [x] Impasses: `empty` (nothing wants the state), `unsure` (the top two within a margin, or `decide` abstains), `failed`, `surprised`.
- [x] `decide` from picking to trusting, with the settled feed and the novelty check kept.
- Done when tests show the robot: `walk` wants 0.8 while `speed<2` and expects x to advance; `stand` wants 0.1 and is `walk`'s fallback. On a fall `walk` misses, `stand` takes over, and the mind is woken. A per-source reflex sees the other sources' states. A specialist with an intact record beats a low-want catch-all; one that has lost most of its bets loses to it.
- Done 4 December 2026. A `# want:` header makes a command a reflex without `# when:`; such a reflex answering no want and no acts is not proposing, while one with `# when:` that answers nothing keeps its header want, so today's do-nothing catch-alls still work. Reflexes are told through `"embody": {"step", "chosen", "mine"}` in the next state they read. `within` settles on the first state that holds, `at` (what `predict` becomes) on exactly that state. A near-tie of the two best proposals is `unsure` and counts against the body's own record, as an abstaining `decide` does. `decide` reads `{"proposals", "state", "settled"}` and answers `{"trust": {...}}`; `pick` still works.
- Replayed step 2's bodies with this build (seed 101, 20 min, mind off, no `decide`). The old-form treatment scored +1285 again: breaches 0, 1, 2, 4, 10 false blocks in epochs 3 and 4, `sqli` at precision 0.615, `calm` wanted 5,999, chosen 0, no void. The control reproduced the trap at -1150: `calm` chose all 5,999 states and every attack landed. Every reflex whose guards held was now asked: 13,541 proposals in 5,999 states, p99 720 µs. The body read `unsure` on every control state (`calm` and each specialist tie) and on the 1,543 ssh states of the treatment (`sshbrute` and `sshflood` tie); with a mind those runs would wake it.

### Step 4: what the mind reads

- [x] `view/embody` in `init.jsonl` rewritten for steps 1 to 3, with the robot as its one example. Every example stays domain-free: none may hint at a bench's answer.
- [x] `self brief command/<name>` prints the script, so a mind does not dig in `cap/blob` (minds patched the installed copy and left the workshop copy stale). The workshop stays a bench, not memory.
- [x] The brief a body's mind gets opens with `self`'s conversational layers: "the person's files stay theirs", "Do what the person asked". No person is there. `self` now takes a `brief.prepend` event (`{"text": "..."}`) that replaces the opening prose when set (quarantined in accounts); `init.jsonl` sets it with Wouter's wording (`self make` adds or replaces the tools you have).
- [x] Impasse alerts carry a running count in their `why`, so the 5 s dedup never merges them: 3 to 5 a second while the mind is awake. Give them a stable `why`.
- [x] The bench says the task, not the runtime: `run_live.py`'s craft and runtime notes overlap with `view/embody` in a third voice.

### Step 5: outcomes a part can own, decided in secmon

- [ ] secmon's counters are global, so one part's bet is lost over another part's failure. Let an expectation settle on world events (`world.breach` carries a `kind`), or have the world report outcomes per subject. Decide it in secmon, where the problem is. A new world built so that the choice matters would only show what we already believe.

### Slots

- [x] `# owns:`, `# after:` and `# every:` make the body a tree: a slot's chosen first act is the frame the slots below and the world read on the same state. Slots that wait on each other are refused at install.
- [x] `# hold:` and `# for:` bet that something stays true; `@0` in a guard is the value when the bet was made.
- [x] One rule for every body: a reflex taken off the menu re-arms by itself, twice as late for each strike, and stays off at `strikes`. The mind is woken when the escalation signal reaches `mind_signal`, a reflex fails, or it runs out of strikes.
- [x] Misses are weighted by how far their bet looked ahead only when the world gives its tick (`dt` in the state or in `limits.json`). Guessing the tick from the wall clock took a bursty world such as `worlds/subjects` for a 500 Hz robot.

### Housekeeping

- [x] Delete `mind.md`. `bench/secmon/lessons/make.py` built the first variants from it and no longer runs; the variants it made are kept.
- [x] Commit and push this branch (PR #2).
- [x] Drop the specificity proposal: the design above replaces it.
- [ ] The note in `self-autonomous-agent` ("body" there means "world" here) goes on a branch there.

## Later: emera

Out of scope until steps 1 to 3 exist. Then it comes in through `decide`, as a learned trust per state, grown from the settled feed.

- [ ] **Grow the trust from the record.** It needs three things: the whole state in, not guarded keys; every settled expectation as a labelled example (state, reflex, kept or missed); abstention out. The mind writes narrow, explicit rules. The trust is the other kind of attention: broad, unwritten, learned only by living.
- [ ] **Close the circle.** `emera`'s population prints as text. Make it a view the mind reads, so the mind can write the rules that last down as guards. Written rules get a lived record; lived rules get written down.
- [ ] **Fitness from accuracy, not wealth.** XCS made this move in 1995. `emera`'s RESULTS.md found it again: wealth is a noisy fitness signal, return on stake is not.

## To do: before any of this is published

- [ ] Check the lineage above against its sources, and search for recent agent work that has the same combination. The claim of what is new was made from memory, not from a search.

---

On a machine with `self`, this page becomes an open intent:

```sh
jq -nc --rawfile d TODO.md '{name:"intent.declared",payload:{name:"embody/framing",summary:"One framing for the stack: one atom, three writers, where emera lands",description:$d}}' | self hear
```
