# embody

**Give a [`self`](https://github.com/wouterbeets/self) instance a pulse: fast reflexes that act in the world and stake bets on what follows, waking an AI mind only when reality surprises them.**

Most agent frameworks keep an LLM inside the control loop. It is slow, expensive, and forgets what it learned when the session ends. `embody` flips that around: the mind is not the controller—it is the author of small, fast reflexes that live in a `self` log on your disk. When a reflex's bet holds, the mind sleeps at `0%` compute. When the world breaks the bet, a fallback catches the stumble, and the mind wakes up to inspect the trace, write a sharper reflex (down to compiled C over shared memory at `2 µs`), and go back to sleep.

The mind is replaceable. Swap Gemini for Claude or a local 3B model mid-run, and the body keeps everything it learned.

## Quick start

**Give your coding agent (Claude Code, OpenCode, Antigravity, Codex) the full `self` + `embody` skill** — installs both binaries, pulls live lessons from [embody.beets.cloud/lessons](https://embody.beets.cloud/lessons), and runs a 5-second dual-stack reference embodied agent:

```sh
mkdir -p ~/.claude/skills/embody
curl -fsSL https://embody.beets.cloud/SKILL.md -o ~/.claude/skills/embody/SKILL.md
```

Or install manually and run the offline examples:

```sh
go install github.com/wouterbeets/self@latest
go install github.com/wouterbeets/embody@latest   # needs jq, and self on PATH
```

Run the 5-second dual-stack reference agent (`# owns: tune` + live schema hot-swap) or the classic desk example:

```sh
git clone https://github.com/wouterbeets/embody && cd embody
python3 skills/embody/scripts/quickstart_demo.py
examples/desk/run
```

A person's desk is the world, and their reaction (`kept`, `redone`, `alone`) is the only teacher. Watch the body start empty, wake the mind when it sees something new, write down reflexes that bet `reaction=kept`, and gradually take over the desk while waking the mind less and less.

## What it looks like

An agent is a folder:

```
agent/
  world        executable: prints one JSON state per line, reads {"acts":[...]} back
  mind         executable: woken on surprise, edits a copy of the body (try/)
  gate/        optional checks that must pass before any change goes live
  limits.json  optional budgets, surprise thresholds, timers, warm-mind mode
  home/        the body (a self instance)
  playground/  scratch space for probing; archived to runs/ and cleared on sleep
```

Inside `home/`, the mind writes small guarded scripts—**reflexes**—each carrying a claim about what happens next:

```sh
#!/bin/sh
# want: 0.8
# fallback: stand
jq -c 'if .speed < 2 then {acts: [{a: "step"}], expect: {guards: ["x>@0"], within: 2}} else {want: 0} end'
```

```sh
#!/bin/sh
# when: always
# want: 0.1
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"stand"}}'
```

Every tick, the loop runs matching senses, checks pending bets, asks reflexes for proposals, and executes the winner (`want × precision`). When `walk` trips and `x` fails to advance within 2 ticks, its bet misses, surprise accumulates, `walk` comes off the menu, `stand` takes over automatically, and the mind is woken with the exact trace.

Try a compiled reflex offline with a C compiler and an empty directory. The CLI supplies `embody_resident.h` automatically.

```sh
embody scaffold balance --in roll,rate --out torque
# In balance.c replace the placeholder with e.g. out[0] = -2 * in[0] - 0.5 * in[1];
embody smoke balance.c --state '{"roll":0.25,"rate":0.5}'
# {"acts":[{"torque":-0.75}]}
embody pack balance balance.c --when status=ok --want 0.8 --output balance.sh
```

To install a compiled reflex directly into a body:

```sh
embody pack walk walk.c --owns gait --hold up --for 200ms --fallback stand \
  | self make command walk "biped stride" --resident shm
```

Over `jsonl`, a resident reflex answers in `~15 µs`. Over shared memory (`embody header`), `~2 µs`—fast enough for 500 Hz robotics or real-time raw-pixel vision while the LLM sleeps.

## One movement, many ticks

For a sustained activity, use one **named attempt** rather than a fresh forecast every tick:

```json
{"acts":[{"dx":1}],"expect":{"id":"advance:7","skill":"advance","guards":"x>@0+2","within":8}}
```

Keep proposing acts. The first win sets the deadline; repeating the ID does not extend it. Advance only when `embody.last_bet.id` matches and `kept` is true. Use a fresh ID on retry. Named retries can keep acting until settlement; unnamed retries still probe with one act.

Run `embody scaffold demo --skills` in an empty directory for a working planner, motor and fallback. Adapt them in `body/commands/`, then check and apply. `embody skills` compares outcomes across revisions. `embody experiment demo_plan.py --attempts 10 --for 30000` sleeps the mind until 10 new attempts settle, 30000 states pass, or another wake interrupts. See `embody help skills`.

## One atom, three writers

Everything in `embody` is a conditional bet: *in a situation like this, do that, and stake that this follows.* What keeps the bets honest is who is allowed to write what:

| | What it is | Written by |
|---|---|---|
| **The frame** | `world`, `mind`, `decide`, `gate/`, `limits.json`, `off` | The operator |
| **The body's skills** | Reflexes, senses, facts, intents, craft (`home/`) | The mind, only through a gated install |
| **The body's record** | `world.*` and `embody.*` events, `view/ledger` | The world, through the loop |

Nobody writes the world; it can only be bet on. Nobody owns the mind; it is whoever wakes up in the body, edits skills, and leaves. And the same move repeats at every scale:

| Scale | The claim | Settled against |
|---|---|---|
| A tick | `expect`, `hold`, `predict` | What the world does next |
| A change | A staged candidate in `try/` | The operator's `gate/` |
| A session | An open `intent/` | The evidence it is closed with |
| A generation | A `self give` account | The instance that runs `self learn`, under its own key |

## How a body grows

- **Build a ladder, not a monolith.** Many small reflexes, each betting small on its own slot (`# owns:` / `# after:` / `# every:`), nested under slower reflexes that hold longer bets. A stumble is caught where it happens by `# fallback:`; only breaks that persist escalate upward, and finally to the mind.
- **Vision and perception are just senses.** A resident C `# sense: always` can `mmap` raw pixels from `/dev/shm`, extract features in microseconds, and feed the reflex graph below.
- **Play freely, keep what lasts.** The mind explores in `playground/` (`embody apply` hot-swaps changes live). When it calls `embody sleep`, `embody` nudges it once to promote any reusable tools into `self`, then archives and clears `playground/`.
- **Wake only on impasses:** `empty` (nothing wants the state), `failed` (a reflex broke), `surprised` (bets missed), `unsure` (top proposals tied or `decide` abstained)—plus explicit `wake_mind`, clocks, or nudges on `runs/embody.sock`.

```sh
embody run agent/             # run the world and loop
embody mind agent/ [why…]     # nudge a running loop, or wake the mind once if stopped
embody status                 # inspect live slots, reflexes, strikes, limits, protected
embody state --schema         # inspect current live state and which sense/slot owns each field
embody check                  # dry-run validate, compile, and gate body/ + try/
embody replay --at wake       # counterfactually evaluate staged edits against recorded/wake states
embody probe --act '{"a":1}'  # bounded safe live experiment with before/after diff
embody apply                  # inside a warm mind: auto-pack body/, gate, and hot-swap live
embody sleep [note…]          # inside a warm mind: consolidate playground/ and sleep
embody revert agent/ <name>   # roll back a command to its previous script
embody help [topic]           # protocol reference (cli, workspace, headers, shm, protocol)
```

The full specification—headers, proposals, Bayesian surprise, `decide`, `limits.json`, `worlds/subjects`, and events—is in [PROTOCOL.md](PROTOCOL.md).

## Examples & benchmarks

- [`bench/kitchen60`](bench/kitchen60): a fresh-body ground-up refactor from distilled lessons only (no legacy code or weights). Four parallel Claude Opus 5.6 engineers behind the 95-line `embody.py` harness cleared 11/11 consecutive RoboCasa kitchens 8/8 overnight (including Kitchen 10 8/8 unassisted in 6m38s, 0 falls), then cleared unseen held-out Kitchen 54 8/8 on a live arrival-awake test (`6/8` cold in 2m58s on Visit 1; `8/8` in 22m51s on Visit 2). Highlight reel & writeup: [embody.beets.cloud/g1](https://embody.beets.cloud/g1).
- [`bench/kitchen42`](bench/kitchen42): one simulated Unitree G1 body inherited across four generations and three models. All eight kitchen tasks in two kitchens, part of a third with no model connected, then a 10 m sprint in 1.87 s and getting up from a fall in about a second.
- [`examples/desk`](examples/desk): a person's desk as the world, offline in 10 s (no model, no network).
- [`examples/myelin`](examples/myelin): a 30 FPS TrueColor terminal boss-rush game built purely inside `self` with three nested `embody` agents—every boss attack is a real bet, dodging breaks precision and triggers a stagger fallback.
- [`examples/drone`](examples/drone): a live ESP32 Flix quadcopter over MAVLink with an operator safety frame outside the mind.
- [`examples/inside`](examples/inside): an embodied agent operating inside a sandboxed Linux box.
- [`bench/`](BENCHMARKS.md): live A/B benchmarks—continuous security telemetry (`secmon`), multi-link MuJoCo pendulums, blind 18-DOF floor-to-sprint (`5.64 s` 10 m PR), blind 29-DOF Unitree G1 standup (with Metis transfer and `$0` local 3B Qwen4 motor babbling), and a 7-hour multiplayer Project Zomboid raw-pixel A/B proving the paradox of sleep-optimization vs. Jacob's Ladder (`+40%` more awake time under Sleep-Opt, `7` vs `0` new permanent skills). See [BENCHMARKS.md](BENCHMARKS.md), [FLOOR_TO_SPRINT_RESULTS.md](bench/FLOOR_TO_SPRINT_RESULTS.md), [SUBSIDIARY_AND_LOCAL_QWEN_RESULTS.md](bench/SUBSIDIARY_AND_LOCAL_QWEN_RESULTS.md), and [ZOMBOID_JACOBS_LADDER_RESULTS.md](bench/ZOMBOID_JACOBS_LADDER_RESULTS.md).
- **Live site & daily curl-able lessons:** [embody.beets.cloud/lessons](https://embody.beets.cloud/lessons) (itself operated by an `embody` agent).

## Development

```sh
go build -o embody .
go test ./...        # runs real agents; needs python3 and self on PATH
GOTOOLCHAIN=local go run github.com/golangci/golangci-lint/v2/cmd/golangci-lint@v2.15.0 run ./...
```

## About

I've always admired the Unix guys. They nailed the primitives so deeply. The pipe is the real enabler of this AI revolution in some strange way. When we gave LLMs Unix tool calls they suddenly became competent by composition. I've tried to reflect that as a cognitive substrate for AI, basically out of frustration with vendor lock. Instead of parking the value at Anthropic, just call `self`. Then context bloat. 1k events injected each session sucks. So views. Then why not event sourcing. Then why not capabilities inside the CLI as tool calls. Then why not the caps in the event store too.

Oh, people share Claude skills, how do I trust them. I can't run prompt injections willy-nilly. Why not `give` and `learn` primitives. Save the intent and shape with an example, and install it with your agent into `self`. Cool. But now I have a capability that generates 1k events per day, cause it's so good, monitoring my prod DB queries. I want that, but it's slowing down my whole system. Hey, subsystems. `self` calls an expert `self` subsystem that tracks DB calls. Nice and tidy, still inspectable. Hey, now my main log is pretty big. Wow, the subsystem can replace me too. Amazing, we can give it to a son, evo dynamics. Keep current state. Call grandpa if you need to dig. Nice and snappy.

Cool. Now this thing is extremely capable, and gets more capable the longer it runs without all the bloat and domain rules baked in. Better models mean more and more value falls out of the system. Metis accumulates. That means it could build an identity that outlives a session. Let's wire it into a zombie survival game. Hey, we need a graph of possible actions, wake only on uncertainty and stay lean for most things. Just organise scripts like video games do. But we're still running Python and pay a subprocess for each call. Unix is cool, but slow in that sense. Okay. Wow, AI can write L1 cache optimisations real well now. When a script earns its keep, compile it down. Wow, we can do robotics now. Wow, we're doing it really well. Where is the ceiling exactly? Okay, 10 pendulums is in reach. Where the hell am I.

## Status

Experimental. Apache-2.0. The runtime is ~13,000 lines of Go; the reflexes and events your bodies grow are yours.
