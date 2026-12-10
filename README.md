# embody

A loop that drives a [self](https://github.com/wouterbeets/self) instance.

```sh
go install github.com/wouterbeets/embody@latest # needs jq, and self on PATH
go build -o embody .
go test ./...        # runs real agents; also needs python3
GOTOOLCHAIN=local go run github.com/golangci/golangci-lint/v2/cmd/golangci-lint@v2.15.0 run ./... # the rules in .golangci.yml
```

## Three writers

A reflex is a bet: in a state like this, do that, and stake that this follows. What keeps the bets honest is who writes what.

| | What it is | Written by |
|---|---|---|
| **The frame** | Which `world`, which `mind`, `decide`, `gate/`, `limits.json`, `off` | The operator |
| **The body's skills** | A self instance: reflexes, senses, facts, intents, craft | The mind, and only through an install |
| **The body's record** | `world.*` and `embody.*` events, `view/ledger` | The world, through the loop |

Nobody writes the world. It can only be bet on. The `world` executable is not the world either: it is the agent's slice of it, what can be sensed and what can be done. `worlds/subjects` shows the difference, since it runs views and commands that live in the body. That is why a robot's motors are world and a shell script is body.

Nobody writes the mind. It is whoever wakes up in the body: it reads what is there, changes the skills, and leaves. A better model can take its place and nothing is lost.

The goal is to cross as much of the world as possible without waking the mind. It is woken when the body is stuck, an **impasse**, or when something asks for it:

| why | when |
|---|---|
| impasse `empty` | no reflex wants the state |
| impasse `failed` | what applied failed |
| impasse `surprised` | what applied lost its bets |
| impasse `unsure` | the two best proposals were within the margin, or the decider did not recognise the state |
| `asked` | a sense, a reflex or the world asked for the mind |
| `clock` | `wake_every` or `wake_daily` came round |
| `nudge` | from outside: `embody mind`, or a nudge on the socket |

The same move happens at every scale: a claim, settled against something its maker cannot write.

| scale | the claim | settled against |
|---|---|---|
| a tick | `expect`, `predict` | what the world does next |
| a change | the candidate | the operator's gates |
| a session | an intent | the evidence it is closed with |
| a generation | an account given | the instance that learns it, under its own key |

A gate that runs the candidate against a simulator the mind built finds only where the body disagrees with what the mind believes. Where the mind is wrong, only the world can say.

## An agent is a folder

```
agent/
  world        executable: prints one JSON state per line, reads one {"acts":[...]} line back
  mind         executable: the prompt on stdin, SELF_HOME is a copy of the body it may change
  init.jsonl   optional: the events a new body starts from, in place of embody's own
  decide       executable, optional: trusts each proposal for this state, or abstains
  gate/        executables, optional: all must exit 0 before a change is installed
  goal.md      optional legacy file: migrated once into self as intent/goal
  limits.json  optional: what crosses to the world, and how often the mind is woken
  home/        the body
  playground/  the mind's scratch space for probing and exploring: archived to runs/ and cleared on sleep; what a later mind needs goes into self (existing work/ folders still work)
  runs/        every mind session and gate output, trace.jsonl
  off, off-mind  present when the agent, or only its mind, is switched off
```

`world`, `mind`, `init.jsonl`, `decide`, `gate/` and `limits.json` are the operator's. Nothing in them is part of the body, so nothing the mind installs can change them. The operator puts `decide` there, and what it knows comes from the record: the state, and how each bet settled.

```sh
embody run agent/               # start the world and loop
embody mind agent/ [why…]       # wake the mind now
embody apply                    # inside a warm mind: validate, build, gate and hot-swap staged try/ changes live
embody sleep [note…]            # inside a warm mind: record embody.slept and let go until the next wake
embody revert agent/ <name>     # reinstall the previous script of a command
embody pack <name> <main.c> …   # print a script that carries C source and builds it before it first runs
embody header                   # print embody_resident.h
```

A running loop reads the body when it starts and after its own installs. Stop it before `embody mind` or `embody revert`.

## A reflex

A reflex is a self command that reads each state and proposes: what to do, how much it wants that, and what it bets follows. The loop chooses one proposal and only its acts reach the world. A robot that walks while it can:

```sh
#!/bin/sh
# want: 0.8
# fallback: stand
jq -c 'if .speed < 2 then {acts: [{a: "step"}], expect: {guards: ["x>\(.x)"], within: 2}} else {want: 0} end'
```

and one that stands, in the older form that prints one `embody.act` event per act:

```sh
#!/bin/sh
# when: always
# want: 0.1
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"stand"}}'
```

`walk` wants 0.8 while `speed<2` and bets that `x` passes where it is now within 2 states. `stand` wants 0.1 and is walk's fallback. When the robot falls, walk misses, comes off the menu, stand takes over, and the mind is woken. Make one with `self make command <name> <summary> < script`. `self view graph` lists every reflex and its header.

| line | meaning |
|---|---|
| `# when:` | a free prefilter: guards that must all hold for the reflex to be run on a state at all: `key` (present and truthy), `!key` (present and falsy), `key=value` (or `key=a|b` for either), `key!=value`, `key<n`, `key<=n`, `key>n`, `key>=n`, `always`. Nested fields `a.b`, list items `q.3`. A key the state lacks matches nothing. Without it the reflex reads every state |
| `# want:` | how much the outcome of this reflex is worth, from 0 to 1 (default 1), when its reply does not say. It is the author's call, not a measure of confidence: the world's measure is precision |
| `# expect:` | guards that must hold on a later state, when the reply carries no `expect`. `@0` is a field's value when the bet was made: `x>@0+1` bets that `x` grows by more than 1 |
| `# within:` | how many states later at most (default 1), or a time such as `2m` |
| `# hold:` | guards that must hold on every state of this subject until `# for:` has passed: an invariant, missed on the first state that breaks it |
| `# for:` | how many states, or how long, a `# hold:` lasts |
| `# owns:` | the slot this reflex proposes for (default `world`); see Slots below |
| `# after:` | slots this one runs after, besides those its `# when:` reads |
| `# every:` | how many states, or how long, a slot keeps its last frame before its reflexes are asked again |
| `# fallback:` | the reflex that stands in when this one is taken off the menu. Without one, a reflex is never taken off. It is a reflex like any other; give it `# when: never` to keep it off the menu until then |
| `# sense:` | not a reflex but a sense: it prints one JSON object, merged into the state before reflexes see it |
| `# on:` | not on the menu: it runs when the world reports that event, such as `world.error`, with the event on stdin; `# when:` then guards the event's payload |
| `# resident:` | `jsonl` or `shm`; keeps the reflex process alive across ticks (also emitted automatically by `embody pack`). Reinstalling an existing resident command without `--resident` or `# resident:` is refused |

A command with none of `# when:`, `# want:`, `# expect:`, `# hold:`, `# owns:`, `# fallback:`, `# sense:` or `# on:` is an ordinary command and `embody` leaves it alone. Header lines are read up to the first line that is not a comment. One that cannot be read refuses the change that carries it.

A reflex answers a state with one proposal, `{"want": 0.8, "acts": [...], "expect": ..., "wake_mind": "<why>"}`, every field optional:

- `want`, from 0 to 1, is the header's `# want:` when absent. 0 means "not me": the reflex has nothing to propose for this state. A reflex without `# when:` that answers with no want and no acts is not proposing either. A want outside 0 to 1 is a failure of the reflex.
- `acts` go to the world if this proposal is chosen, and are dropped if it is not.
- `expect` replaces the header's `# expect:` and `# within:` for this proposal; `null` makes no bet. It is a guard string (`"x>4 !fallen"`), a list of guard strings, or an object:

| field | meaning |
|---|---|
| `guards` | a guard string or list, as in `# when:` |
| `near` | fields that must be within a tolerance of a number: `{"x": 4}` |
| `tol` | the tolerance, per field `{"x": 0.5}` or for all `0.5` (default 0.25) |
| `within` | kept on the first later state that holds, at most that many states later (default 1), or within a time such as `"2m"` |
| `at` | checked on exactly that many states later instead; a field that state lacks is not checked |
| `subject` | the subject it is about (default the state's) |

A one-shot reflex reads the state on stdin and prints its proposal as one line, or one `{"name":"embody.act","payload":{...}}` line per act (a payload that carries `acts` is a failure of the reflex), or both. A command declared `--resident jsonl` or `--resident shm` is kept running: one state line in, one proposal line out, about 15 µs a step, or about 2 µs over shared memory with `embody_resident.h`. A resident reply that is neither a proposal nor carries `acts` is one act. Over shared memory, an output named `want` is the want, and the others are the act's fields. A resident reply may still carry `"predict": {"expect": {field: value}, "tol": {field: tolerance}, "horizon": n}` (over shared memory, outputs `predict.expect.<field>`, `predict.tol.<field>`, `predict.horizon`): it is the expectation `{"near": …, "tol": …, "at": n}`, and is owed next to `expect`.

Every reflex is told which proposal was chosen. The next state it reads carries `"embody": {"step": n, "chosen": "<name>", "mine": true}`: on step `n`, the last state this reflex read, the proposal of `<name>` ran, and `mine` says whether it was this reflex's own. It also carries `signal`, the escalation signal so far, and `fallback`, the slots whose fallback stands in now, as `{"<slot>": 1}`. Over shared memory, name `embody.mine`, `embody.step`, `embody.signal` or `embody.fallback.<slot>` among the inputs. A resident reflex without `# when:` reads every state, so a reflex for one source can keep what it saw on the others' and act on it when its own comes. Guards are checked on the state without this field.

Every reflex whose guards admit a state is run on it, chosen or not. A one-shot reflex is a new process each time, so its `# when:` is what keeps the cost down: guard it to the states it can want, or make it resident. Its script runs whether or not it is chosen; only its acts are dropped, so keep side effects in acts.

## The loop

A state may carry what the world observed: `{"t": 4, "events": [{"name": "error", "payload": {...}}]}` appends `world.error` to the body and runs the reflexes that are `# on: world.error`.

For each state: take in the world's events, run the senses in name order, check what earlier reflexes expected, then ask every reflex whose guards hold for its proposal.

- The loop runs the proposal with the highest `want × trust`; trust is the reflex's precision, or what `decide` says. Only its acts are delivered, and only its expectation is owed. The reflex that was chosen last for this subject keeps control unless another beats it by more than `hold_margin` (default 0.1), so two near-equal reflexes do not take turns on every state; one taken off the menu loses control to its fallback at once. The name breaks only exact ties.
- When the two best proposals are within `hold_margin` of each other, the body is unsure; that counts as a missed bet of the body's own choice, `-log2(1 - precision)` bits, where precision is how often it chose clearly. The first of a run is recorded as `embody.unsure`; when the run reaches `surprise` bits the mind is woken, impasse `unsure`.
- An expectation whose reflex was outscored before it settled is void, not missed: it is dropped, and counted as `void` in the ledger. One that missed and took its own reflex off the menu counts as missed.
- No proposal that wants the state, for `stall` states in a row (default 3), wakes the mind, impasse `empty`, then after twice as many each time. A state on which a reflex failed is not empty: the failure is the impasse.
- Every expectation is a bet, settled against the world: kept when it comes true in time, missed when it does not. The ledger counts each reflex's kept and missed bets; its precision starts at 0.9, the bet its author made that it works.
- A miss carries `-log2(1 - precision)` bits of surprise: a trusted reflex that misses surprises a lot, a noisy one little. A kept bet ends the run of misses. When a run (per reflex and subject) reaches `surprise` bits (default 10), a reflex with a fallback is taken off the menu, with the fallback standing in, recorded as `embody.withdrawn`. A reflex that fails or takes longer than a minute is taken off at once. Each time counts a strike, and a kept bet takes one away. The reflex comes back by itself, recorded as `embody.rearmed`, after `rearm_after` (by default once both 10 states and 2 s have passed), twice as long for each further strike it holds. At `strikes` strikes (default 5) it stays off until it is installed again. A reflex with no fallback stays on the menu, since nothing would answer the world in its place; that is recorded as `embody.held`, and the mind is woken once, until the reflex keeps a bet or acts without failing again.
- Taking a reflex off wakes the mind when the reflex failed, when it reached its last strike, or when the escalation signal reaches `mind_signal` (default `surprise`). The signal adds up the surprise of the reflexes taken off, each weighted by how far its bet looked ahead: the horizon over 0.5 s, from 0.01 to 4, so a 2 ms bet that misses counts for little and a bet over seconds for a lot. The weighting needs the world's tick: `dt` in the state, or `dt` in `limits.json`, in seconds per state. Without one every miss counts in full, so with the default `mind_signal` a reflex taken off for its misses always wakes the mind. Each kept bet lets the signal fade by 1.5%, and waking the mind clears it.
- A chosen proposal with no expectation is counted as `unbet`: it ruled nothing out.
- An expectation that already holds when it is made, on the state the act was made on, earns nothing when kept: it is counted as `unbet`. When it is missed it carries its surprise bits as any miss does, and can wake the mind or take the reflex off the menu, but it does not change the reflex's precision. A bet that nothing will go wrong is an alarm; a bet on a change is what earns trust.
- The body can ask for the mind: a sense, or the world, puts `"wake_mind": "<why>"` in the state, or a reflex, chosen or not, puts it in its proposal or prints `{"name":"embody.wake","payload":{"why":"…"}}`. It wakes the mind once when it starts or its reason changes, not on every state.
- `wake_every` wakes the mind every that many states (integer) or wall-clock duration (e.g. `"5m"`), `wake_daily` once a day at that local time. While a warm mind is open the clock waits, but a warm mind whose log has been silent for a whole `wake_every` duration, without calling `embody sleep`, hears the clock once, and again only after it has written something since.
- Only an empty state makes the loop wait for the mind. For every other wake the world keeps running on the body as it is. A wake that comes while the mind is at work waits, and goes to the next mind.
- Every action is counted against `per_step` and `per_day` unless a `free` guard matches it. What is refused is recorded as `embody.limited`.

`decide` is the operator's, and no install changes it. It does not pick: it trusts. It is asked when several reflexes propose, and reads one line, `{"proposals": [{"reflex", "want", "expect"}], "state": {...}, "settled": [...]}`, with `menu` also listing the names. It answers `{"trust": {"<name>": t}}`, a trust from 0 to 1 for the proposals it knows; the others keep their precision. `{"pick": "<name>"}` or a bare name still works, as trust 1 for that proposal and 0 for the rest. Printing nothing, or naming nothing that was proposed, is abstaining: it does not recognise this state. The body still chooses on precision, so the world keeps moving, and the abstention makes the body unsure: impasse `unsure`, as above.

A `decide` with `# resident: jsonl` among its first comment lines is kept running, in `playground/`, and asked on every state with a proposal, even one: abstaining is how it says the whole state is unfamiliar. `settled` holds the bets settled since it was last asked, each `{"reflex", "subject", "kept", "state", "step"}`, with `state` the state the bet was made on.

`embody` always reads the world, even while a reflex or an install is slow: it works on the newest state, carries the events of the states it skipped into it, and counts them as `skipped` in the trace. When the world ends, it says why and after which step, on stderr and as `embody.ended`.

The boundary is the box, not `embody`: run the mind where it can read the live body but not write it. Then the only way into the body is an install, and the record of what the world did, `embody.*` and `world.*` events and `view/ledger`, is not the mind's to write. A candidate's `embody.*` and `world.*` events are dropped, and one that changes `view/graph` or `view/ledger` is refused.

The daily count is taken from the counted `embody.sent` events of the last 24 hours, so a restart does not reset it. While `off` is present nothing runs or acts and the mind is not woken; the trace still records, as `off: <names>`, the reflexes whose guards held.

`limits.json`: `{"per_step": 8, "per_day": 40, "free": ["a=look"], "stall": 3, "surprise": 10, "mind_per_day": 20, "mind_timeout": "20m", "gate_timeout": "30m", "retries": 1, "wait_on_empty": true, "warm_mind": false, "wake_every": "5m", "wake_daily": "18:00", "try_skip": ["worktrees"], "hold_margin": 0.1, "rearm_after": "30s", "strikes": 5, "mind_signal": 10, "dt": 0.002, "require_bets": false}`. `try_skip` names what in the body's folder is not copied into try. `require_bets` trusts a proposal with no bet at 0.15, and wakes the mind when a reflex that is not another's fallback acts `stall` times in a row without one. It reads no script: a bet is whatever the proposal carries. A key `embody` does not know is refused.

## Slots

A body that does everything in one reflex is hard to trust and hard to fix. Slots let it be a tree instead: a slow reflex sets a frame, faster ones carry it out, and each bets at its own timescale.

A reflex with `# owns: tactic` proposes for the slot `tactic` instead of the world. The loop asks the slots in order, then the world. In each slot it chooses one proposal as it does for the world, and the first act of the chosen proposal becomes `state.tactic` (a key `a.b` becomes nested), so the reflexes of later slots and of the world read it on the same state. Nothing a slot proposes reaches the world. A slot runs after the slots its reflexes' `# when:` read and those named in `# after:`; slots that wait on each other are refused when the change is installed. With `# every: 4` (or `# every: 2s`), a slot keeps its last frame for that long before its reflexes are asked again.

```sh
# owns: tactic
# every: 1s
# expect: x>@0+1
# within: 5s
```

```sh
# owns: gait
# when: tactic.vx>1
# hold: up
# for: 200ms
# fallback: stand_still
```

Each slot has its own fallbacks, misses and strikes, so a stumble low in the tree is caught there and the reflex re-arms, while the frame above it holds. A broken frame high in the tree, a bet that looked far ahead, wakes the mind.

## Many subjects

A state with a `subject` field is about that one thing among many: a pull request, a ticket, a child's message. A reflex's `expect` is then owed per subject, and one given a time (`# within: 3m`) is missed when the time passes, whether or not that subject is heard of again.

`worlds/subjects` is a world for this. It runs the views named in `subjects.json`, each printing `[{"subject": …, "state": …, "ctx": …}]`, and sends one state per subject when its state changes, and again after `retry` seconds if it has not. An action `{"run": "<command>", …}` makes it run that self command in the body with the state and the action as JSON on stdin. It runs the listed `sensors` on their intervals, and sends `{"tick": true}` when nothing else has happened for a while.

```json
{"domains": [{"name": "desk", "sense": "sense.tickets"}], "sensors": [{"run": "poll.inbox", "every": "15s"}], "poll": 5, "tick": 60, "retry": 300}
```

Give every state a reflex, even if it does nothing, or the mind is woken for a state that needs no action. Set `wait_on_empty` to false so one unknown state does not hold up the other subjects.

## The mind

embody tells the mind nothing the body does not hold. A new body is seeded from `init.jsonl`, the operator's or embody's own: embody's declares `view/embody`, how this runtime works, and `view/craft`, both printed on arrival and both the mind's to refine. Seeding happens once, recorded as `embody.initialised`, and skips any capability the body already has.

Waking the mind runs `./mind` in `playground/` with a prompt on stdin: the body's own `self` brief (open `intent/*`, `--brief` views such as `view/embody`, `view/craft` and `view/graph`, commands), why it was woken, the state, and why its last change was refused if it was. `SELF_HOME` points at **try**, a copy of the body. The mind changes try with ordinary `self make` and `self hear`. `EMBODY_LIVE` is the real body, to read.

In **warm-mind mode** (`"warm_mind": true` in `limits.json` or `# mode: stream` at the top of `./mind`), the mind stays open across turns over JSONL on stdin:

- **Live surprise injection**: while the mind is awake, new surprises, reflexes taken off the menu, timers, or external `{"op":"nudge","source":"…","note":"…"}` messages on `runs/embody.sock` are recorded as `embody.alert` and injected straight into the open mind without restarting it.
- **Atomic live hot-swap (`embody apply`)**: validates, builds, gates and installs staged changes in `try/` off the tick loop; the loop only swaps in the new graph while keeping working memory intact.
- **Voluntary sleep (`embody sleep [note]`)**: if the mind left files in `playground/`, the first call holds sleep and injects a one-time consolidation nudge listing those files so reusable tools can be promoted into `self`; the next call records `embody.slept`, closes stdin so it exits cleanly (`0` idle compute), and archives & clears `playground/` into `runs/`.

When a one-shot mind exits (or a warm mind calls `embody apply` / exits with staged changes), what it added to try is the **candidate**. `embody` then:

1. reads the headers of every script in it,
2. builds every reflex that carries source, so one that does not compile is refused here,
3. runs every `gate/*` with `SELF_HOME` set to try, once per changed command, with `EMBODY_REFLEX`, `EMBODY_CANDIDATE` and `EMBODY_PREV` naming it and its installed predecessor.

If all of that passes and the body's graph has not changed meanwhile, the candidate is **installed** into the body, whole, and recorded as `embody.installed`. Otherwise all of it is dropped, recorded as `embody.refused`, and the mind is woken again with the reason, `retries` times.

## What is recorded

In the body's log: `embody.woke` and `embody.alert`, each with its `cause` (`impasse`, `asked`, `clock`, `nudge`) and, for an impasse, which one, `embody.installed`, `embody.refused`, `embody.surprised` (the first miss of a run, for bets that are not resident predictions), `embody.withdrawn` (earlier logs call it `embody.deopt`) with its `strikes`, `embody.rearmed`, `embody.held`, `embody.unsure`, `embody.initialised`, `embody.scored` (each reflex's record, every minute and at the end: `kept`, `missed`, `unbet`, `wanted`, the states it proposed on, `chosen`, the states its proposal ran on, and `void`, its bets dropped because another reflex outscored it), `embody.ended`, `embody.slept`, `embody.limited`, `embody.failed`, `embody.reverted`, and `embody.sent` for each action of a reflex that is not resident, and for each resident action counted against `per_day`. Every decision, with its latency, how many reflexes proposed and whether the body was unsure, goes to `runs/trace.jsonl`, so a reflex answering 500 times a second does not flood the log.

`self view ledger` prints one line per reflex: name, kept, missed, unbet, precision, rev, wanted, chosen, void. A reflex that proposed a thousand times and was chosen never reads `wanted 1000, chosen 0`: another reflex won those states.

## Bench

Three live benchmarks live under `bench/`, with full verified A/B results in [BENCHMARKS.md](BENCHMARKS.md):

- `bench/secmon/run_live.py`: continuous security telemetry with changing schemas, attack campaigns, VIP/proxy traps, and tightening latency SLAs.
- `bench/robo/run_live.py` & `bench/robo/run_swarm.py`: 500 Hz 12-DOF MuJoCo humanoid with random hardware faults, firmware schema updates, and multi-robot `self give` / `self learn` capability swarms.
- `bench/pendulum/run.py`: MuJoCo multi-link inverted pendulum swing-up and fault detection (`frozen` and `live`).

## About

I've always admired the Unix guys. They nailed the primitives so deeply. The pipe is the real enabler of this AI revolution in some strange way. When we gave LLMs Unix tool calls they suddenly became competent by composition. I've tried to reflect that as a cognitive substrate for AI, basically out of frustration with vendor lock. Instead of parking the value at Anthropic, just call `self`. Then context bloat. 1k events injected each session sucks. So views. Then why not event sourcing. Then why not capabilities inside the CLI as tool calls. Then why not the caps in the event store too.

Oh, people share Claude skills, how do I trust them. I can't run prompt injections willy-nilly. Why not `give` and `learn` primitives. Save the intent and shape with an example, and install it with your agent into `self`. Cool. But now I have a capability that generates 1k events per day, cause it's so good, monitoring my prod DB queries. I want that, but it's slowing down my whole system. Hey, subsystems. `self` calls an expert `self` subsystem that tracks DB calls. Nice and tidy, still inspectable. Hey, now my main log is pretty big. Wow, the subsystem can replace me too. Amazing, we can give it to a son, evo dynamics. Keep current state. Call grandpa if you need to dig. Nice and snappy.

Cool. Now this thing is extremely capable, and gets more capable the longer it runs without all the bloat and domain rules baked in. Better models mean more and more value falls out of the system. Metis accumulates. That means it could build an identity that outlives a session. Let's wire it into a zombie survival game. Hey, we need a graph of possible actions, wake only on uncertainty and stay lean for most things. Just organise scripts like video games do. But we're still running Python and pay a subprocess for each call. Unix is cool, but slow in that sense. Okay. Wow, AI can write L1 cache optimisations real well now. When a script earns its keep, compile it down. Wow, we can do robotics now. Wow, we're doing it really well. Where is the ceiling exactly? Okay, 10 pendulums is in reach. Where the hell am I.
