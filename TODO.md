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

- [ ] Rewrite "Three words" in the README around the three writers. Give the record its own row.
- [ ] Say once that the `world` executable is not the world. It is the agent's slice of it: what can be sensed and what can be done. `worlds/subjects` is the case that shows it, since it runs views and commands that live in the body.
- [ ] Give the workshop (`work/`) a sentence. It is a bench, not memory: what a later mind needs goes into `self`.
- [ ] Give `decide` an owner. The README lists it in the folder and assigns it to no one. Proposed: it belongs to the record half of the body. It reads the whole state and the ledger, and no install changes it.
- [ ] One vocabulary. Words of a body for the parts (world, body, mind, reflex, sense, wake, sleep). Words of a wager for trust (bet, kept, missed, unbet, precision, surprise). Take the JIT words out of the prose: "deopts" at README.md:123 and mind.md:20 and :33 becomes "taken off the menu". Decide whether the event `embody.deopt` is renamed too; the benches under `bench/` read it.
- [ ] One word for the mind being woken because the body is stuck. Proposed: impasse. Three kinds exist today: nothing applies (empty menu), what applied failed, what applied lost its bets. The other wakes are not impasses: the body asks, the clock, a nudge from outside.
- [ ] Put the table of scales in the README, and cut the places that explain each level on its own.
- [ ] In `self-autonomous-agent`, note in the README and the paper that "body" there means "world" here.

## To do: the mechanism

- [ ] **Let `decide` abstain.** Today an answer that is not on the menu falls back to the best record without a trace. Let it say "I do not recognise this", and count that as surprise that can wake the mind. `saa` had this as `unsure`; it was lost on the way here. It is a fourth kind of impasse: several apply and nothing can choose.
- [ ] **Surprise where nobody bet.** Surprise exists only where a bet was written. `unbet` counts the blind spot; `wake_every` and Watch cover it by having the expensive mind keep vigil. A cheap sense of "this whole state is unfamiliar" is the missing part.
- [ ] **Grow the decider from the record.** This is where `emera` lands. It needs three things: the whole state in, not guarded keys; every settled bet as a labelled example (state, reflex, kept or missed); abstention out. The mind writes narrow, explicit rules. The decider is the other kind of attention: broad, unwritten, learned only by living.
- [ ] **Close the circle.** `emera`'s population prints as text. Make it a view the mind reads, so the mind can write the rules that last down as guards. Written rules get a lived record; lived rules get written down.
- [ ] **Fitness from accuracy, not wealth.** XCS made this move in 1995. `emera`'s RESULTS.md found it again: wealth is a noisy fitness signal, return on stake is not.

## To do: before any of this is published

- [ ] Check the lineage above against its sources, and search for recent agent work that has the same combination. The claim of what is new was made from memory, not from a search.

---

On a machine with `self`, this page becomes an open intent:

```sh
jq -nc --rawfile d TODO.md '{name:"intent.declared",payload:{name:"embody/framing",summary:"One framing for the stack: one atom, three writers, where emera lands",description:$d}}' | self hear
```
