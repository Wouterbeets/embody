# embody

A loop that drives a [self](https://github.com/wouterbeets/self) instance.

```sh
go build -o embody . # needs jq, and a self built from its main branch, on PATH
go test ./...        # runs real agents; also needs python3
```

## Three words

| | What it is | Who changes it |
|---|---|---|
| **World** | What is out there and what it allows: what can be seen, what can be done, what happens next, what counts as winning | Not the agent |
| **Body** | Everything the agent does without thinking. It is a self instance: commands are reflexes and senses, the log is memory | The mind |
| **Mind** | A visitor. Woken when the body does not know what to do, it changes the body and leaves | |

The line between world and body needs no mechanism of its own: the world is everything outside the instance, the body is the instance.

A reflex's `expect` is the smallest model: one belief about what the world does next. A simulator the mind builds is the same idea, larger, and it speaks the world's protocol so a candidate body can be run against it. Surprise is the model disagreeing with the world. The world always wins; winning only counts there.

## An agent is a folder

```
agent/
  world        executable: prints one JSON state per line, reads one {"acts":[...]} line back
  mind         executable: the prompt on stdin, SELF_HOME is a copy of the body it may change
  decide       executable, optional: menu then state on stdin, prints one reflex name
  gate/        executables, optional: all must exit 0 before a change is installed
  goal.md      optional legacy file: migrated once into self as intent/goal
  limits.json  optional: what crosses to the world, and how often the mind is woken
  home/        the body
  work/        the mind's workshop; it stays between wakes
  runs/        every mind session and gate output, trace.jsonl
  off, off-mind  present when the agent, or only its mind, is switched off
```

`world`, `mind`, `gate/` and `limits.json` are the operator's. Nothing in them is part of the body, so nothing the mind installs can change them.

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

A reflex is a self command whose script says, at its top, when it applies:

```sh
#!/bin/sh
# when: !phone.home
# expect: status=away
# within: 2
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"status","to":"away"}}'
```

It reads the state on stdin and prints `embody.act` events; each payload goes to the world. Make one with `self make command <name> <summary> < script`. `self view graph` lists every reflex and its header.

| line | meaning |
|---|---|
| `# when:` | guards that must all hold: `key` (present and truthy), `!key` (present and falsy), `key=value` (or `key=a|b` for either), `key!=value`, `key<n`, `key<=n`, `key>n`, `key>=n`, `always`. Nested fields `a.b`, list items `q.3`. A key the state lacks matches nothing |
| `# expect:` | guards that must hold on a later state |
| `# within:` | how many states later at most (default 1), or a time such as `2m` |
| `# sense:` | not a reflex but a sense: it prints one JSON object, merged into the state before guards and reflexes see it |
| `# on:` | not on the menu: it runs when the world reports that event, such as `world.error`, with the event on stdin; `# when:` then guards the event's payload |
| `# fallback:` | the reflex that stands in when this one is taken off the menu. It is a reflex like any other; give it `# when: never` to keep it off the menu until then |
| `# resident:` | `jsonl` or `shm`; keeps the reflex process alive across ticks (also emitted automatically by `embody pack`). Reinstalling an existing resident command without `--resident` or `# resident:` is refused |

A command with none of `# when:`, `# sense:` or `# on:` is an ordinary command and `embody` leaves it alone. Header lines are read up to the first line that is not a comment. One that cannot be read refuses the change that carries it.

A command declared `--resident jsonl` or `--resident shm` is kept running: one state line in, one action line out, about 15 µs a step, or about 2 µs over shared memory with `embody_resident.h`. Its reply may carry `"predict": {"expect": {field: value}, "tol": {field: tolerance}, "horizon": n}`, checked n states later.

## The loop

A state may carry what the world observed: `{"t": 4, "events": [{"name": "error", "payload": {...}}]}` appends `world.error` to the body and runs the reflexes that are `# on: world.error`.

For each state: take in the world's events, run the senses in name order, check what earlier reflexes predicted, then take the menu, every reflex whose guards hold.

- One reflex on the menu runs. Several are a choice for `decide`, or the first by name.
- None, for `stall` states in a row (default 3), wakes the mind, then after twice as many each time.
- Every `expect` and every resident `predict` is a bet, settled against the world: kept when it comes true in time, missed when it does not. The ledger counts each reflex's kept and missed bets; its precision starts at 0.9, the bet its author made that it works.
- A miss carries `-log2(1 - precision)` bits of surprise: a trusted reflex that misses surprises a lot, a noisy one little. A kept bet ends the run of misses. When a run (per reflex and subject) reaches `surprise` bits (default 10), the reflex is taken off the menu until it is installed again, its fallback stands in, and the mind is woken. A reflex that fails or takes longer than a minute is taken off at once.
- An act with no bet, from a reflex with no `expect` that returned no `predict`, is counted as `unbet`: it ruled nothing out. When several reflexes apply, `decide` picks one if the agent has it; otherwise the one with the best record.
- The body can ask for the mind: a sense, or the world, puts `"wake_mind": "<why>"` in the state, or a reflex prints `{"name":"embody.wake","payload":{"why":"…"}}`. It wakes the mind once when it starts, not on every state.
- `wake_every` wakes the mind every that many states (integer) or wall-clock duration (e.g. `"5m"`), `wake_daily` once a day at that local time.
- Only an empty menu makes the loop wait for the mind. For every other wake the world keeps running on the body as it is. A wake that comes while the mind is at work waits, and goes to the next mind.
- Every action is counted against `per_step` and `per_day` unless a `free` guard matches it. What is refused is recorded as `embody.limited`.

`embody` always reads the world, even while a reflex or an install is slow: it works on the newest state, carries the events of the states it skipped into it, and counts them as `skipped` in the trace. When the world ends, it says why and after which step, on stderr and as `embody.ended`.

The boundary is the box, not `embody`: run the mind where it can read the live body but not write it. Then the only way into the body is an install, and the record of what the world did, `embody.*` and `world.*` events and `view/ledger`, is not the mind's to write. A candidate's `embody.*` and `world.*` events are dropped, and one that changes `view/graph` or `view/ledger` is refused.

The daily count is taken from the counted `embody.sent` events of the last 24 hours, so a restart does not reset it. While `off` is present nothing acts and the mind is not woken; the trace still records, as `off: <names>`, what the menu held.

`limits.json`: `{"per_step": 8, "per_day": 40, "free": ["a=look"], "stall": 3, "surprise": 10, "mind_per_day": 20, "mind_timeout": "20m", "gate_timeout": "30m", "retries": 1, "wait_on_empty": true, "warm_mind": false, "wake_every": "5m", "wake_daily": "18:00", "try_skip": ["worktrees"]}`. `try_skip` names what in the body's folder is not copied into try. A key `embody` does not know is refused.

## Many subjects

A state with a `subject` field is about that one thing among many: a pull request, a ticket, a child's message. A reflex's `expect` is then owed per subject, and one given a time (`# within: 3m`) is missed when the time passes, whether or not that subject is heard of again.

`worlds/subjects` is a world for this. It runs the views named in `subjects.json`, each printing `[{"subject": …, "state": …, "ctx": …}]`, and sends one state per subject when its state changes, and again after `retry` seconds if it has not. An action `{"run": "<command>", …}` makes it run that self command in the body with the state and the action as JSON on stdin. It runs the listed `sensors` on their intervals, and sends `{"tick": true}` when nothing else has happened for a while.

```json
{"domains": [{"name": "desk", "sense": "sense.tickets"}], "sensors": [{"run": "poll.inbox", "every": "15s"}], "poll": 5, "tick": 60, "retry": 300}
```

Give every state a reflex, even if it does nothing, or the mind is woken for a state that needs no action. Set `wait_on_empty` to false so one unknown state does not hold up the other subjects.

## The mind

Waking the mind runs `./mind` in `work/` with a prompt on stdin: the body's own `self` brief (open `intent/*`, `--brief` views such as `view/craft` and `view/graph`, commands), the short runtime contract, why it was woken, the state, and why its last change was refused if it was. `SELF_HOME` points at **try**, a copy of the body. The mind changes try with ordinary `self make` and `self hear`. `EMBODY_LIVE` is the real body, to read.

In **warm-mind mode** (`"warm_mind": true` in `limits.json` or `# mode: stream` at the top of `./mind`), the mind stays open across turns over JSONL on stdin:

- **Live surprise injection**: while the mind is awake, new surprises, deopts, timers, or external `{"op":"nudge","source":"…","note":"…"}` messages on `runs/embody.sock` are recorded as `embody.alert` and injected straight into the open mind without restarting it.
- **Atomic live hot-swap (`embody apply`)**: validates, builds, gates and installs staged changes in `try/` off the tick loop; the loop only swaps in the new graph while keeping working memory intact.
- **Voluntary sleep (`embody sleep [note]`)**: records `embody.slept` and closes the mind's stdin so it finishes its turn and exits cleanly (`0` idle compute) until the next surprise or check-in wakes it.

When a one-shot mind exits (or a warm mind calls `embody apply` / exits with staged changes), what it added to try is the **candidate**. `embody` then:

1. reads the headers of every script in it,
2. builds every reflex that carries source, so one that does not compile is refused here,
3. runs every `gate/*` with `SELF_HOME` set to try, once per changed command, with `EMBODY_REFLEX`, `EMBODY_CANDIDATE` and `EMBODY_PREV` naming it and its installed predecessor.

If all of that passes and the body's graph has not changed meanwhile, the candidate is **installed** into the body, whole, and recorded as `embody.installed`. Otherwise all of it is dropped, recorded as `embody.refused`, and the mind is woken again with the reason, `retries` times.

A gate that runs a candidate against a model the mind built can only find where the body disagrees with what the mind believes. It cannot find where the model is wrong. That is what `expect` is for: world disagrees with model, surprise, the mind corrects the model, gates a new body against it, installs.

## What is recorded

In the body's log: `embody.woke`, `embody.installed`, `embody.refused`, `embody.surprised` (the first miss of a run, for bets that are not resident predictions), `embody.deopt`, `embody.scored` (each reflex's record, every minute and at the end), `embody.ended`, `embody.alert`, `embody.slept`, `embody.limited`, `embody.failed`, `embody.reverted`, and `embody.sent` for each action of a reflex that is not resident, and for each resident action counted against `per_day`. Every decision, with its latency, goes to `runs/trace.jsonl`, so a reflex answering 500 times a second does not flood the log.

## Bench

Three live benchmarks live under `bench/`, with full verified A/B results in [BENCHMARKS.md](BENCHMARKS.md):

- `bench/secmon/run_live.py`: continuous security telemetry with changing schemas, attack campaigns, VIP/proxy traps, and tightening latency SLAs.
- `bench/robo/run_live.py` & `bench/robo/run_swarm.py`: 500 Hz 12-DOF MuJoCo humanoid with random hardware faults, firmware schema updates, and multi-robot `self give` / `self learn` capability swarms.
- `bench/pendulum/run.py`: MuJoCo multi-link inverted pendulum swing-up and fault detection (`frozen` and `live`).

## About

I've always admired the Unix guys. They nailed the primitives so deeply. The pipe is the real enabler of this AI revolution in some strange way. When we gave LLMs Unix tool calls they suddenly became competent by composition. I've tried to reflect that as a cognitive substrate for AI, basically out of frustration with vendor lock. Instead of parking the value at Anthropic, just call `self`. Then context bloat. 1k events injected each session sucks. So views. Then why not event sourcing. Then why not capabilities inside the CLI as tool calls. Then why not the caps in the event store too.

Oh, people share Claude skills, how do I trust them. I can't run prompt injections willy-nilly. Why not `give` and `learn` primitives. Save the intent and shape with an example, and install it with your agent into `self`. Cool. But now I have a capability that generates 1k events per day, cause it's so good, monitoring my prod DB queries. I want that, but it's slowing down my whole system. Hey, subsystems. `self` calls an expert `self` subsystem that tracks DB calls. Nice and tidy, still inspectable. Hey, now my main log is pretty big. Wow, the subsystem can replace me too. Amazing, we can give it to a son, evo dynamics. Keep current state. Call grandpa if you need to dig. Nice and snappy.

Cool. Now this thing is extremely capable, and gets more capable the longer it runs without all the bloat and domain rules baked in. Better models mean more and more value falls out of the system. Metis accumulates. That means it could build an identity that outlives a session. Let's wire it into a zombie survival game. Hey, we need a graph of possible actions, wake only on uncertainty and stay lean for most things. Just organise scripts like video games do. But we're still running Python and pay a subprocess for each call. Unix is cool, but slow in that sense. Okay. Wow, AI can write L1 cache optimisations real well now. When a script earns its keep, compile it down. Wow, we can do robotics now. Wow, we're doing it really well. Where is the ceiling exactly? Okay, 10 pendulums is in reach. Where the hell am I.
