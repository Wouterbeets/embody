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

## Plan: one reflex function

Written 4 December 2026, after the secmon prompt batches (`bench/secmon/results/*novelty*`, `*lesson-*`, `*v2*`, `*opus-*`). The score there only tells us so much; the batches were for judging the shape of the setup. What they showed:

- Minds build one `when: always` reflex that does everything, so the ledger has one row and the decider nothing to choose.
- The one run that built a graph (`v2b-compound`: one reflex per `src`, plus a catch-all) scored worst. One reflex runs per state, ties go by name, and the catch-all `calm` won 5,403 states while the specialists won none.
- The mind saw a breach "while only calm ran" and added another specialist. The ledger lists only reflexes that ran, so "applied a thousand times, chosen never" cannot be seen.
- Bets are mostly on harm (`vip_complaints=0`) or absent. Where a mind bet on the job, the world's counters are global, so one part's bet was lost over another part's failure, and the mind removed it.
- Opus understood the world better (it solved epoch 3 and fixed its own bets) and still lost its first minutes: its first bet was too precise, the reflex was taken off the menu 16 s after install, and nothing stood in. The hold rule above is the answer.

### Phase 1: a reflex is one function

- [ ] A reflex reads a state and replies `{"want": w, "acts": [...], "expect": {...}, "tol": {...}, "horizon": n}`, optionally with `"wake_mind"`. `w` is in [-1, 1]; at or below 0 the reflex does not apply. "I want this because I expect this outcome."
- [ ] The loop asks every reflex, runs the acts of the one with the highest `want × trust`, and owes only that reflex's expectation. The want is the mind's call (purpose); the trust is the world's (competence). A detour that moves away from the goal for a while is not punished, because the want is the mind's, not a function of distance to the goal.
- [ ] `# when:` stays, optional, as a free prefilter, so a forked reflex is not run for a state it cannot want. `# expect:`, `# within:` and the resident `predict` become the reply above. A reflex in today's form keeps working: guards that hold count as want 1, and its header bet stays its expectation.
- [ ] `decide` goes. Impasses become: `empty` (nothing wants the state), `unsure` (the top two `want × trust` within a margin), `failed`, `surprised`.
- [ ] The fallback stays a hard edge: surprise past the limit swaps to the fallback at once, and only when there is one.
- [ ] The novelty check survives as a sense seeded from `init.jsonl`: it puts `wake_mind` in the state when a state's shape is new. The mind may refine it like any skill.
- Done when a test runs the robot: `walk` wants 0.8 while `speed<2` and expects x to advance; `stand` wants 0.1 and is `walk`'s fallback. On a fall `walk` misses, `stand` takes over, and the mind is woken. A catch-all with a low want never beats a specialist that wants the state.

### Phase 2: trust is earned against "nothing changes"

- [ ] A settled expectation earns credit only for fields it predicted would change and that did change. Predicting that the state stays as it is earns nothing. Trust is the precision over credited expectations, with today's 0.9 prior.
- Done when a test shows a reflex that always predicts persistence staying at its prior, and one that predicts motion climbing.

### Phase 3: the record shows the choice

- [ ] `embody.scored` and `view/ledger` give each reflex: wanted (states where its want was above 0), chosen, kept, missed, unbet, trust, and calibration (mean want when kept against when missed).
- Done when `v2b-compound` replayed would read "sqli wanted 1,180, chosen 0" off the ledger.

### Phase 4: what the mind reads

- [ ] `view/embody` in `init.jsonl` rewritten for phases 1–3, with the robot as its one example. Every example stays domain-free: none may hint at the bench's answer.
- [ ] The brief a body's mind gets opens with `self`'s conversational layers: "the person's files stay theirs", "Do what the person asked". No person is there. `self` needs a way to print the brief without that layer, or a layer for a body. The wording is Wouter's (his draft: "`self make` adds or replaces the tools you have").
- [ ] A mind should not have to dig in `cap/blob` for its own reflex: minds patched the installed copy and left the workshop copy stale. Either `self brief command/<name>` prints the script, or the contract says to install only from the workshop file.
- [ ] Impasse alerts carry a running count in their `why`, so the 5 s dedup never merges them: 3 to 5 a second while the mind is awake. Give them a stable `why`.
- [ ] The bench says the task, not the runtime: `run_live.py`'s craft and runtime notes overlap with `view/embody` in a third voice.

### Phase 5: a world where the choice matters

- [ ] A walker or pendulum world under `bench/` with reflexes in real competition: walk, turn, stand, a detour.
- [ ] Decide there how a part can own its outcome: expectations that settle on world events (`world.breach` already carries a `kind`), or worlds that report outcomes per subject.

### Housekeeping, first

- [x] Delete `mind.md`. `bench/secmon/lessons/make.py` built the first variants from it and no longer runs; the variants it made are kept.
- [ ] Commit this branch in pieces: the framing words; wake causes and `embody.withdrawn`; `decide` abstaining and resident (phase 1 removes it); the hold rule; refusing wrapped acts; `init.jsonl`; the bench options and variants. The note in `self-autonomous-agent` goes on a branch there.
- [ ] Drop the specificity proposal: phase 1 replaces it.

Order: housekeeping, then phases 1 to 3 as one change, since none makes sense alone, then phase 4, then phase 5, then the benches again.

## Later: emera

Out of scope until phases 1 and 5 exist. Then it comes in as a second, learned want per reflex, next to the mind's, trained on the settled expectations of phase 2.

- [ ] **Grow the decider from the record.** It needs three things: the whole state in, not guarded keys; every settled bet as a labelled example (state, reflex, kept or missed); abstention out. The mind writes narrow, explicit rules. The decider is the other kind of attention: broad, unwritten, learned only by living.
- [ ] **Close the circle.** `emera`'s population prints as text. Make it a view the mind reads, so the mind can write the rules that last down as guards. Written rules get a lived record; lived rules get written down.
- [ ] **Fitness from accuracy, not wealth.** XCS made this move in 1995. `emera`'s RESULTS.md found it again: wealth is a noisy fitness signal, return on stake is not.

## To do: before any of this is published

- [ ] Check the lineage above against its sources, and search for recent agent work that has the same combination. The claim of what is new was made from memory, not from a search.

---

On a machine with `self`, this page becomes an open intent:

```sh
jq -nc --rawfile d TODO.md '{name:"intent.declared",payload:{name:"embody/framing",summary:"One framing for the stack: one atom, three writers, where emera lands",description:$d}}' | self hear
```
