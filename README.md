# saa

A loop that drives a [self](https://github.com/wouterbeets/self) instance.

```sh
go build -o saa .    # needs jq, and a self built from its main branch, on PATH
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
  goal.md      optional: what winning is, shown to the mind
  limits.json  optional: what crosses to the world, and how often the mind is woken
  home/        the body
  work/        the mind's workshop; it stays between wakes
  runs/        every mind session, gate and experiment output, trace.jsonl
  off, off-mind  present when the agent, or only its mind, is switched off
```

`world`, `mind`, `gate/` and `limits.json` are the operator's. Nothing in them is part of the body, so nothing the mind installs can change them.

```sh
saa run agent/               # start the world and loop
saa mind agent/ [why…]       # wake the mind now
saa revert agent/ <name>     # reinstall the previous script of a command
saa pack <name> <main.c> …   # print a script that carries C source and builds it before it first runs
saa header                   # print saa_resident.h
```

## A reflex

A reflex is a self command whose script says, at its top, when it applies:

```sh
#!/bin/sh
# when: !phone.home
# expect: status=away
# within: 2
cat >/dev/null
echo '{"name":"saa.act","payload":{"a":"status","to":"away"}}'
```

It reads the state on stdin and prints `saa.act` events; each payload goes to the world. Make one with `self make command <name> <summary> < script`. `self view graph` lists every reflex and its header.

| line | meaning |
|---|---|
| `# when:` | guards that must all hold: `key` (present and truthy), `!key` (present and falsy), `key=value` (or `key=a|b` for either), `key<n`, `key<=n`, `key>n`, `key>=n`, `always`. Nested fields `a.b`, list items `q.3`. A key the state lacks matches nothing |
| `# expect:` | guards that must hold on a later state |
| `# within:` | how many states later at most (default 1), or a time such as `2m` |
| `# sense:` | not a reflex but a sense: it prints one JSON object, merged into the state before guards and reflexes see it |
| `# on:` | not on the menu: it runs when the world reports that event, such as `world.error`, with the event on stdin; `# when:` then guards the event's payload |
| `# fallback:` | the reflex that stands in when this one is taken off the menu. It is a reflex like any other; give it `# when: never` to keep it off the menu until then |
| `# deopt:` | how many missed predictions in a row take it off the menu (default 3) |

A command with none of `# when:`, `# sense:` or `# on:` is an ordinary command and `saa` leaves it alone. A header line that cannot be read refuses the change that carries it.

A command declared `--resident jsonl` or `--resident shm` is kept running: one state line in, one action line out, about 15 µs a step, or about 2 µs over shared memory with `saa_resident.h`. Its reply may carry `"predict": {"expect": {field: value}, "tol": {field: tolerance}, "horizon": n}`, checked n states later.

## The loop

A state may carry what the world observed: `{"t": 4, "events": [{"name": "error", "payload": {...}}]}` appends `world.error` to the body and runs the reflexes that are `# on: world.error`.

For each state: check what earlier reflexes predicted, take in the world's events, run the senses, then take the menu, every reflex whose guards hold.

- One reflex on the menu runs. Several are a choice for `decide`, or the first by name.
- None, for `stall` states in a row (default 3), wakes the mind, then after twice as many each time.
- A reflex that fails, or misses its predictions `deopt` times in a row, is taken off the menu; its fallback stands in and the mind is woken.
- An `expect` that does not come true wakes the mind once, and again only after it has held and failed anew.
- The body can ask for the mind: a sense, or the world, puts `"wake_mind": "<why>"` in the state, or a reflex prints `{"name":"saa.wake","payload":{"why":"…"}}`. It wakes the mind once when it starts, not on every state.
- `wake_every` wakes the mind every that many states, `wake_daily` once a day at that local time.
- Only an empty menu makes the loop wait for the mind. For every other wake the world keeps running on the body as it is, unless `patient` is set.
- Every action is counted against `per_step` and `per_day` unless a `free` guard matches it. What is refused is recorded as `saa.limited`.

Before it runs a reflex, `saa` checks that the installed file is the script the log installed. One that differs is not run, and is recorded as `saa.tampered`.

The daily count is taken from the `saa.sent` events of the last 24 hours, so a restart does not reset it. While `off` is present the trace still records, as `off: <names>`, what the menu held.

`limits.json`: `{"per_step": 8, "per_day": 40, "free": ["a=look"], "stall": 3, "deopt": 3, "mind_per_day": 20, "mind_timeout": "20m", "gate_timeout": "30m", "retries": 1, "patient": false, "wait_on_empty": true, "wake_every": 400, "wake_daily": "18:00", "try_skip": ["worktrees"]}`. `try_skip` names what in the body's folder is not copied into try.

## Many subjects

A state with a `subject` field is about that one thing among many: a pull request, a ticket, a child's message. A reflex's `expect` is then owed per subject, and one given a time (`# within: 3m`) is missed when the time passes, whether or not that subject is heard of again.

`worlds/subjects` is a world for this. It runs the views named in `subjects.json`, each printing `[{"subject": …, "state": …, "ctx": …}]`, and sends one state per subject when its state changes, and again after `retry` seconds if it has not. An action `{"run": "<command>", …}` makes it run that self command in the body with the state and the action as JSON on stdin. It runs the listed `sensors` on their intervals, and sends `{"tick": true}` when nothing else has happened for a while.

```json
{"domains": [{"name": "desk", "sense": "sense.tickets"}], "sensors": [{"run": "poll.inbox", "every": "15s"}], "poll": 5, "tick": 60, "retry": 300}
```

Give every state a reflex, even if it does nothing, or the mind is woken for a state that needs no action. Set `wait_on_empty` to false so one unknown state does not hold up the other subjects.

## The mind

Waking the mind runs `./mind` in `work/` with a prompt on stdin: how the body works, `goal.md`, why it was woken, the state, and why its last change was refused if it was. `SELF_HOME` points at **try**, a copy of the body. The mind changes try with ordinary `self make` and `self hear`. `SAA_LIVE` is the real body, to read.

When the mind exits, what it added to try is the **candidate**. `saa` then:

1. reads the headers of every script in it,
2. runs any `saa.experiment {name, cmd, expect, timeout, why}` the mind left, with no mind attached, and checks `expect` against the last JSON object it prints,
3. builds every reflex that carries source, so one that does not compile is refused here,
4. runs every `gate/*` with `SELF_HOME` set to try, once per changed command, with `SAA_REFLEX`, `SAA_CANDIDATE` and `SAA_PREV` naming it and its installed predecessor.

If all of that passes and the body's graph has not changed meanwhile, the candidate is **installed** into the body, whole, and recorded as `saa.installed`. Otherwise all of it is dropped, recorded as `saa.refused`, and the mind is woken again with the reason, `retries` times.

A gate that runs a candidate against a model the mind built can only find where the body disagrees with what the mind believes. It cannot find where the model is wrong. That is what `expect` is for: world disagrees with model, surprise, the mind corrects the model, gates a new body against it, installs.

## What is recorded

In the body's log: `saa.woke`, `saa.installed`, `saa.refused`, `saa.experimented`, `saa.surprised`, `saa.deopt`, `saa.limited`, `saa.tampered`, `saa.failed`, `saa.reverted`, and `saa.sent` for each action of a reflex that is not resident. Every decision, with its latency, goes to `runs/trace.jsonl`, so a reflex answering 500 times a second does not flood the log.

## Bench

`bench/pendulum/run.py frozen` installs a known controller through pack, gate and install and runs it on unseen seeds. `run.py live` starts from an empty body and a real mind.
