# embody protocol

Complete runtime specification for `embody`: reflex headers, proposals, expectations, slots, Bayesian surprise, escalation, `decide`, warm minds, `playground/`, `limits.json`, `worlds/subjects`, and recorded events.

For the overview and quick start, see [README.md](README.md).

---

## Agent folder layout

```
agent/
  world        executable: prints one JSON state per line, reads one {"acts":[...]} line back
  mind         executable: receives the prompt on stdin; SELF_HOME points to try/
  init.jsonl   optional: events a new body starts from, replacing embody's default seed
  decide       executable, optional: scores trust per proposal for this state, or abstains
  gate/        executables, optional: all must exit 0 before a candidate is installed
  goal.md      optional legacy file: migrated once into self as intent/goal
  limits.json  optional: action limits, surprise thresholds, timers, warm-mind settings
  home/        the live body (self instance)
  body/        editable source checkout of home/ (unpacked C dirs + scripts + views; EMBODY_BODY)
  playground/  scratch space for probing and exploring; archived to runs/ and cleared on sleep
               (existing work/ folders are still recognised when playground/ is absent)
  runs/        mind logs, prompts, gate logs, archived playgrounds, trace.jsonl, embody.sock
  off          present when the whole agent is switched off
  off-mind     present when only the mind is switched off
```

`world`, `mind`, `init.jsonl`, `decide`, `gate/`, and `limits.json` belong to the operator. Nothing the mind installs into `home/` can change them.

---

## CLI

```sh
embody run agent/               # start the world and loop
embody run agent/ --bet-policy=observe-only   # settle bets in shadow, never act on them
embody mind agent/ [why…]       # nudge a running loop, or wake the mind once if stopped
embody status [--json]          # live loop status: slots, reflexes, strikes, limits, protected
embody state [--schema|--diff|--raw]  # live post-sense/slot state, field ownership, or recent diff
embody bets [--reflex X] [--json]     # open bets, deadlines, field deltas, ALREADY_HELD warnings
embody trace [--last N] [--reflex X] [--json]  # recent frames from the in-memory flight recorder
embody diff                     # show uncommitted edits in body/ and staged try/ events
embody check                    # dry-run validate, compile, and gate without deploying or wiping body/
embody replay [--last N|--at wake|--file PATH] [--reflex X] [--json]
                                # counterfactual evaluation of staged changes on recorded/wake states
embody probe --act '<json>' [--for N|2s] [--until '<guards>']
                                # bounded safe live experiment obeying limits.json, returning state diff
embody apply                    # inside a warm mind: auto-pack body/, validate, gate, hot-swap live
embody reset                    # discard uncommitted edits in body/ and try/
embody sleep [note…]            # inside a warm mind: consolidate playground/, record embody.slept, exit
embody revert agent/ <name>     # reinstall the previous script of a command (stop the loop first)
embody scaffold balance --in roll,rate --out torque  # create balance.c
embody smoke balance.c --state '{"roll":1,"rate":0}' # compile and execute one offline SHM step
embody pack <name> <main.c> [--output PATH] …        # print a script or create a new executable
embody unpack <name> [dir]      # extract a packed command back into editable source files + HEADERS
embody header                   # print embody_resident.h (supports top-include via EMBODY_NO_MAIN + EMBODY_MAIN)
embody help [topic]             # print CLI or protocol topic reference (cli, workspace, headers, shm, protocol)
```

`scaffold` creates a C source file with fields in the specified order. The starter sets `want=0` on missing or non-finite inputs. With complete inputs it leaves the header weight in effect unless you explicitly request a `want` output. Replace the placeholder outputs before deploying.

`smoke` builds and executes trusted local source in a temporary directory with the default compiler. It prints the raw SHM proposal as JSON. Guards, competition and world effects require a running loop. Use `embody replay` to check a staged edit against recorded states.

`pack`, `smoke` and workspace builds automatically supply the built-in header for `#include "embody_resident.h"` if there is no local copy beside the including file. A local copy takes precedence. Both `scaffold` and `pack --output` refuse to overwrite existing files.

A running loop reads `home/` at startup and after its own installs. `embody mind` forwards as a live nudge when the loop is running; stop the loop before `embody revert`.

---

## Reflex headers

A `self` command becomes a reflex, sense, or event handler when its leading comment block (up to the first non-comment line) carries any of the headers below. A command with none of them is an ordinary command and `embody` leaves it alone. An unreadable header refuses the install.

| Header | Meaning |
|---|---|
| `# when:` | Free prefilter: space-separated guards that must all hold for the reflex to run on a state: `key` (present and truthy), `!key` (present and falsy), `key=value` (or `key=a\|b`), `key!=value`, `key<n`, `key<=n`, `key>n`, `key>=n`, `always`, `never`. Supports dotted paths (`a.b`) and list indices (`q.3`). A missing key matches nothing. Without `# when:`, the reflex reads every state. |
| `# want:` | Value of this outcome in `[0, 1]` (default `1`) when the reply omits `want`. Purpose, not confidence (confidence is precision). |
| `# expect:` | Guards that must hold on a later state when the reply carries no `expect`. `@0` refers to the field's value when the bet was made (e.g. `x>@0+1`). |
| `# within:` | Maximum states (default `1`) or wall-clock duration (e.g. `2m`, `500ms`) for `# expect:` to hold. |
| `# hold:` | Invariant guards that must hold on every state of this subject until `# for:` passes; missed on the first state that breaks it. |
| `# for:` | Duration or step count for `# hold:`. |
| `# owns:` | Slot this reflex proposes for (default `world`). |
| `# pos:` | Space-separated coordinates for the optional [field](#experimental-field). Omitted coordinates default to zero. |
| `# after:` | Additional slots this slot depends on besides those referenced by `# when:`. |
| `# every:` | Steps or duration a slot keeps its last chosen frame before asking its reflexes again (or fallback cadence for `# async:` slots when no bet is open). |
| `# async:` | Non-world `# owns: <slot>` only: runs the slot off the tick loop without blocking fast reflexes while latching its previous frame. Stays quiet while its `expect` bet is open and wakes immediately when that bet settles (`embody.last_bet` reports the outcome on stdin). |
| `# fallback:` | Reflex that stands in when this reflex is taken off the menu. Without one, a reflex is never withdrawn (it is held and wakes the mind). Give a fallback `# when: never` to keep it off the menu until needed. |
| `# sense:` | Marks a sense (not on the action menu): runs in name order before reflexes, printing one JSON object merged into the state. |
| `# on:` | Event handler (not on the menu): runs when the world reports `world.<event>`, with the event on stdin; `# when:` guards the event payload. |
| `# resident:` | `jsonl` or `shm`; keeps the process alive across ticks (also emitted automatically by `embody pack`). Reinstalling an existing resident command without `--resident` or `# resident:` is refused. |

---

## Proposals and expectations

A reflex answers a state with one JSON proposal (all fields optional):

```json
{"want": 0.8, "acts": [{"a": "step"}], "expect": {"guards": ["x>@0+1"], "within": 2}, "wake_mind": "<why>"}
```

- **`want`** (`[0, 1]`): defaults to `# want:`. `0` means "not me." A reflex without `# when:` returning neither `want` nor `acts` is not proposing. A value outside `[0, 1]` fails the reflex.
- **`acts`**: delivered to the world only if this proposal is chosen; dropped otherwise.
- **`expect`**: replaces `# expect:` / `# within:` for this proposal (`null` makes no bet). Accepts a guard string (`"x>4 !fallen"`), a list of guard strings, or an object:

| Field | Meaning |
|---|---|
| `id`, `skill` | An `id` opts into a [continuous attempt](#named-attempts-and-skills); `skill` optionally groups IDs across revisions. |
| `guards` | Guard string or list of guard strings |
| `near` | Numeric targets within tolerance, e.g. `{"x": 4}` |
| `tol` | Per-field `{"x": 0.5}` or scalar `0.5` tolerance (default `0.25`) |
| `within` | Settled on the first state where it holds, within N steps (default `1`) or duration (`"2m"`) |
| `at` | Checked on the first state about its subject N or more steps later; fields absent on that state are skipped |
| `by` | Checked on the first state about its subject that carries every field it names, or at N steps like `at`: for evidence that arrives later, such as a receipt. One that already holds when made earns nothing |
| `subject` | Subject the bet tracks (default: the current state's subject) |

### Execution modes

- **One-shot:** reads one state JSON line on stdin; prints a proposal line, or one `{"name":"embody.act","payload":{...}}` line per act (a payload carrying `acts` fails the reflex), or both. Guard narrowly with `# when:` to avoid spawning per tick, and keep side effects inside acts.
- **Resident `jsonl`:** stays alive; one state JSON line in, one proposal JSON line out (~15 µs/step). A bare JSON object that is neither a proposal nor carries `acts` is treated as one act. Legacy `"predict": {"expect": {...}, "tol": {...}, "horizon": n}` maps onto `{"near": ..., "tol": ..., "at": n}` alongside `expect`.
- **Resident `shm`:** maps `EMBODY_SHM` via `embody_resident.h` (~2 µs/step). Output `want` sets want; other outputs become act fields; `predict.expect.<f>`, `predict.tol.<f>`, `predict.horizon` encode forecasts.

### Feedback to reflexes

Every reflex whose guards hold runs on the state (chosen or not); only the chosen reflex's acts reach the world. On the next state a reflex reads, it receives:

```json
"embody": {"step": 42, "chosen": "walk", "mine": true, "signal": 1.2, "fallback": {"gait": 1}, "dispatched": {"step": 42, "pick": "walk", "acts": [{"dx": 1}]}}
```

`dispatched` is the kernel's world-level receipt from the previous tick: the winning reflex (`pick`) and surviving `acts` actually written to the world after arbitration, fallback, probe, and `limits.json` (attached whenever `embody` feedback is present, i.e., after a reflex's first tick). Note that `dispatched` records what `embody` sent to the world, not whether the world accepted, clamped, or applied it on that exact tick — worlds with async bridges or actuator clamping should report their own applied-command receipt in the state stream.

Over `shm`, declare `embody.mine`, `embody.step`, `embody.signal`, or `embody.fallback.<slot>` as inputs. Guards are evaluated on the state before `embody` is attached.

---

## Named attempts and skills

`embody sleep --for 200` wakes after 200 incoming states. Add `--until 'ready x>@0+1'` to wake earlier when all guards hold on a new state, relative to the last sensed state at sleep. Or use `embody sleep --for 200 --reflex plan --attempts 3` (equivalent to `embody experiment plan --attempts 3 --for 200`). Other wakes and revisions interrupt the wait. Only `probe` sends test acts.

To stay awake and read live log events instead, use `SELF_HOME="$EMBODY_LIVE" self watch --timeout 30s embody.`. Add `--after ID` to resume from an event cursor. The default `try/` log is a snapshot.

For a multi-step activity use **one named expectation**. In JSONL, send this on entry, then continue proposing acts (or repeat the same expectation):

```json
{"acts":[{"dx":1}],"expect":{"id":"advance:7","skill":"advance","guards":"x>@0+2","within":8}}
```

- Start on the first **chosen** proposal. One open ID per reflex and current subject. Omit `subject` and streaming `predict`. Use a fresh string ID for each attempt (1–96 letters, digits or `._:-`). `skill` is a stable label, defaulting to the reflex name.
- Subsequent acts are covered even without another `expect`. Repeating the ID never resets the clock or stacks forecasts; the first claim wins until settlement. A different ID sent too early is ignored, not queued. Repeating the most recently finished ID earns no credit. Preemption voids the attempt. A world reflex must keep winning; an internal slot may latch. Safety limits, guards and arbitration still apply.
- `within` means reach once. `{"id":"stable:8","hold":"upright","for":1500}` means keep continuously for 1500 steps. `at` only samples once. Named deadlines are required (up to 1000000 steps or 1h); unnamed streaming `at`/`by` are capped at 500 steps. On rearm, a named attempt can keep controlling until its deadline, not just one tick. A lost trial withdraws immediately.
- Only advance when `s.get("embody", {}).get("last_bet", {}).get("id")` matches **your current ID** and `kept` is true. Handle `void` (interrupted) separately from failure. Feedback includes `made`, `step`, `skill`, and nonempty `subject`. Use a new ID even on retry. Do not send `wake_mind` as a progress message.

**Working example:** run `embody scaffold demo --skills`. Files go to `$EMBODY_BODY/commands`, otherwise an existing `./body/commands`, otherwise the current directory. Override with `--dir DIR` or `--output DIR`. Adapt the toy `x`/`dx` world in `demo_plan.py` (skills with success tests), `demo_motor.py` (fast output) and `demo_rest.py` (fallback). The plan publishes an internal goal; the motor reads it on the same tick. Run `embody check`, `embody replay --at wake`, then `embody apply` when ready. No separate scheduler or SDK.

**Measure:** `embody bets` shows active IDs. `embody skills [--reflex demo_plan.py] [--json]` shows the last eight revisions per skill, oldest first; neutral = kept without evidence of change, void = interrupted. History comes from local `embody.scored` attempt outcomes. Earlier `embody.skill` snapshots seed older history. Replay explains the winner and runner-up by want × trust and the hold margin.

**Sleep through a trial:** after apply, `embody experiment demo_plan.py --skill advance --attempts 10 --for 30000` observes new named attempts and wakes with a summary at 10 settlements or 30000 incoming steps. `--for` is required (1..10000000); omit `--skill` for all skills, `--attempts` for a fixed window. Void does not count. This bounds observation, not execution. Normal sleep consolidation applies; repeat the command if prompted. `embody status` shows progress. Routine asks from that reflex and periodic timer reminders are coalesced; failures, surprises, other wakes and revisions interrupt. The result is logged as `embody.experiment`; the window does not resume after restart. Normal wake limits still apply.

## Loop mechanics

For each incoming state:
1. Ingest any `events` array (`{"name": "error", "payload": {...}}` → `world.error`, triggering `# on: world.error` handlers).
2. Run matching `# sense:` commands in alphabetical name order and merge their JSON into `state`; a field the world sent stays the world's, so a sense adds fields but never overwrites a measurement.
3. Settle pending expectations (`kept` or `missed`).
4. Evaluate internal slots in dependency order, then the world slots in name order.

### Choice, inertia, and `unsure`

- In each slot, the loop selects the proposal with the highest `want × trust`. Under enforcement, history trust starts from ledger precision or, with `require_bets`, `(kept + 1) / (kept + missed + 2)` (initially 0.5 even when `status` shows precision 0.9). It halves for every `surprise` bits missed since the last earned keep. See `limits.json` for unbet proposals. `decide` can override trust.
- The reflex currently in control keeps control unless a challenger beats it by more than `hold_margin` (default `0.1`). Exact ties break by name. Withdrawal to a fallback overrides inertia immediately.
- When the top two proposals are within `hold_margin` (or `decide` abstains), the body is **unsure**: that counts `-log2(1 - precision)` bits against the body's own choice record (`embody.unsure`), waking the mind with impasse `unsure` once a run reaches `surprise` bits.
- Expectations belonging to a reflex that is outscored before they settle are dropped and recorded as `void`.
- `stall` consecutive states with no proposing reflex (default `3`) wake the mind with impasse `empty`, then double the threshold each repeat.

### Bets, precision, withdrawal, and escalation

- Each reflex starts at precision `0.9`. Simultaneous owed outcomes and holds use one prior per reflex per tick. The loop settles holds first within a subject. Forecasts retain their ordered, sequential updates.
- A miss carries `-log2(1 - precision)` bits of surprise; a kept bet that did not already hold resets the miss run.
- When a run (per reflex and subject) reaches `surprise` bits (default `10`), a reflex with a `# fallback:` is taken off the menu (`embody.withdrawn`), handing control to its fallback and adding one strike. A reflex that fails or times out (>1m) is withdrawn immediately.
- Withdrawn reflexes re-arm automatically (`embody.rearmed`) after `rearm_after` (default: both 10 states and 2 s), doubling the cooldown per held strike. Each kept bet heals one strike. At `strikes` (default `5`), it stays off until reinstalled.
- A re-armed reflex is on trial. For an **unnamed** expectation the first act it bets on is a probe, and until the probe's bets settle it is off the menu again, its fallback standing in. A kept probe ends the trial (`embody.requalified`); a lost one withdraws it at once with another strike, whatever its surprise. For a continuous trial use a bounded `expect.id` (see `embody help skills`). Protected async slots are not put on trial.
- A reflex owes one bet per claim and subject: staking the same claim again does not restart its clock, and different claims, such as one per job, settle on their own.
- When lost bets withdraw or hold a reflex, the mind is told the case, after the reason: the bet and its span, the steps and local times it was staked and lost on, the acts the reflex sent with it, the fields it named then and now, the ten fields that changed most meanwhile, and its record with its last 20 outcomes (`K`/`M`). The case goes to the mind only; the logged `why` stays one line.
- A reflex with no `# fallback:` is never removed: it is recorded as `embody.held` and wakes the mind once until it keeps a bet or runs cleanly again.
- Withdrawal wakes the mind if the reflex failed, hit its final strike, or pushed its slot's escalation signal to `mind_signal` (default `surprise`). Each withdrawal adds its surprise weighted by `horizon / 0.5s` clamped to `[0.01, 4]` when `dt` is known (from state or `limits.json`), or unweighted otherwise. Each slot's signal decays exponentially by wall time (`60 s` half-life), independent of bet frequency or other slots; waking the mind clears it.
- An expectation that already holds when placed earns nothing when kept (`unbet`) and does not reset the miss run; if it later misses, it still carries surprise and can withdraw/wake without altering precision. This covers `at` forecasts too: one whose guards and `near` fields already hold on the state it is made on (skipping fields that state lacks, as settlement does) is `unbet` when kept, and so is one that settles on a state lacking every field it names. A `# hold:` invariant is exempt: it is meant to hold when made, and keeping it for its whole span earns `kept`.

---

## Slots

A reflex with an internal `# owns: <slot>` proposes for `<slot>` instead of `world`. Its chosen proposal's first act is merged into `state.<slot>` (dotted keys nest) for downstream slots and `world` on the same tick. Cycles in slot dependencies are refused at install time. `# every: <steps|duration>` holds the slot's last frame before re-evaluating.

Adding `# async:` to a non-world `# owns: <slot>` runs its proposals on a background goroutine so slow perception, world-model views, or general cognition never stall the tick loop; the previous frame remains latched until the reply lands (stale replies after a graph swap are discarded). When an `# async:` slot stakes an `expect` bet, the slot sleeps until that bet settles (`kept` or `missed`) and wakes immediately with `embody.last_bet` on stdin; without an open bet it falls back to `# every:`.

Each slot maintains its own fallbacks, misses, and strikes so fast low-level stumbles are absorbed locally while slow high-level breaks escalate to the mind.

### World output slots

The default `world` slot keeps the winner's ordered list of acts. Use `# owns: world.left`, `# owns: world.right` and similar names for independently selected contributions to **one** additional object. For example, `{"u.0":0.2}` and `{"u.1":-0.1}` yield one frame with both fields. Choose distinct top-level keys. Two arrays called `u` collide even if they intend to drive different elements.

A shard can abstain or submit one nonempty object. On a collision the earlier slot wins by name and the entire later fragment is rejected. Malformed fragments are rejected too. The loop records `embody.conflict`. The combined frame is subject to limits as one act and follows any ordinary acts. A rejected or budget-blocked fragment receives no choice credit and opens no bets. Only use these slots with worlds that support the resulting wire format.

### Experimental field

Build with `go build -tags embody_field .` and include a `field` object in `limits.json` to enable the field. Default builds accept `--cut-field` as a no-op and reject `field.enabled: true`. The [paired adaptation benchmark](bench/field/README.md) tests communication and evolution separately.

```json
{
  "field": {
    "enabled": true,
    "seed": 42,
    "inputs": {"roll": 1, "imu.roll_deg": 57.29578},
    "outputs": {"u.0": 1, "u.1": 1},
    "max_in": 0.04,
    "max_out": 0.08,
    "max_want": 0.35,
    "fuzz": 0.015,
    "learn_rate": 0.08,
    "evo_steps": 0,
    "evo_every": 8,
    "persist": false
  }
}
```

- `# pos: -0.3 0` places a reflex in the field. Missing coordinates default to zero. `lambda` (default 1) sets spatial reach, `dim` (1–16, default 4) sets signal dimensions, and `sigma` (default 0) optionally discounts dissimilar signals. A withdrawn reflex cannot participate in the next snapshot. Field trust uses historical evidence. The betless proposal penalty applies only to actual proposals.
- `inputs` lists continuous dotted state paths and their positive normalization scales. `outputs` lists numeric act keys or array elements and their positive absolute bounds. Neither list has implicit entries. Modulation uses multiplicative gains and preserves zero. Guards and bets see the unmodified state. A zero want always abstains. Keep IDs, flags and discrete actions out of the lists.
- Defaults for `max_in`, `max_out`, `max_want`, `fuzz` and `learn_rate` are 0.15, 0.25, 0.35, 0.03 and 0.08 respectively. Each accepts 0–1. Explicit zero disables the corresponding modulation, exploration or reinforcement. Zero input modulation still permits sensing. Output bounds apply during enabled output modulation.
- The field freezes neighbor signals before proposals. Noise is keyed by seed, reflex, tick and channel. `embody run agent/ --cut-field` or `"cut":true` blocks neighbor signals while preserving local exploration and reinforcement. `observe-only` skips outcome feedback into the field. Each enforced bet keeps the features and perturbations from its own choice until settlement or cancellation.
- Evolution is opt-in. Every `evo_every` ticks (default 8), one sender tries `evo_steps` mutations (0–64, default 0) over up to 64 frames. The proxy is next-tick neighborhood surprise prediction error. Trials run synchronously. Check latency and task performance separately.
- `runs/tissue_summary.json` contains periodic and final diagnostics. With `persist` enabled, enforced runs also save learned parameters in `runs/field-<configuration hash>.json` each minute and at clean exit. Loading requires matching configuration and command revision. The replay window, live signals and open bets restart empty. Keep persistence disabled for independent trials.

---

## `decide`

An optional operator-owned executable in `agent/decide` that scores trust (never changed by installs). Asked whenever multiple proposals compete (or on every state with a proposal when declared `# resident: jsonl`).

- **Input:** `{"proposals": [{"reflex", "want", "expect"}], "menu": [...], "state": {...}, "settled": [...]}`. Each `settled` item is `{"reflex", "subject", "kept", "state", "step"}`.
- **Output:** `{"trust": {"<name>": 0.95}}` (trust in `[0, 1]`; omitted proposals keep ledger precision). Legacy `{"pick": "<name>"}` or a bare name sets trust `1` for that reflex and `0` for others. Empty output or naming nothing proposed abstains (body falls back to precision and records `unsure`).

---

## Warm minds, gates, and `playground/`

Waking the mind runs `./mind` in `playground/` with `SELF_HOME` pointing to `try/` (a copy of `home/`), `EMBODY_LIVE` pointing to `home/`, `EMBODY_BODY` pointing to `body/` (an editable source checkout of `home/` with unpacked C/C++ directories and read-only protected commands), `EMBODY_DIR` pointing to `agent/`, and `EMBODY_SOCK` pointing to `runs/embody.sock`.

In **warm-mind mode** (`"warm_mind": true` in `limits.json`, or `# mode: stream` in `./mind`), `./mind` stays open across turns via NDJSON on stdin:

- Live surprises, withdrawals, timers, and `{"op":"nudge","source":"…","note":"…"}` messages on `runs/embody.sock` are recorded as `embody.alert` and injected straight into the open mind.
- `embody status`, `embody state [--schema|--diff|--raw]`, `embody bets`, and `embody trace` query live memory directly over `EMBODY_SOCK`.
- `embody diff`, `embody check`, and `embody replay` inspect, dry-run validate/compile/gate, and counterfactually evaluate edits in `body/` + `try/` against the in-memory flight recorder or wake state without mutating live or wiping edits.
- `embody probe --act '<json>' [--for N|2s] [--until '<guards>']` sends live acts for a tick count (default one) or wall duration, obeying `limits.json`. It stops on the guard, 5000 ticks or 10s, whichever comes first, and returns the before/after state diff.
- `embody apply` auto-packs edited C/C++ directories in `body/`, validates headers/guards/fallbacks, compiles packed sources, runs every `gate/*` executable (`SELF_HOME=try`, `EMBODY_REFLEX`, `EMBODY_CANDIDATE`, `EMBODY_PREV`), and atomically swaps the new graph live while keeping the mind open. Any failure drops the candidate (`embody.refused`) and resets `try/`, while leaving `body/` and `playground/` untouched so the mind can fix and re-run `embody check` / `embody apply`.
- `embody sleep [note]` ends the wake cleanly (`0` idle compute). If the mind created files inside `playground/` (excluding operator-seeded files present at startup), the first `embody sleep` holds sleep and injects a one-time `"kind": "sleep"` consolidation nudge listing those files so reusable helpers or orientation tools can be promoted into `self` (`self make command`). The next `embody sleep` records `embody.slept`, closes stdin, and archives mind-created files from `playground/` into `runs/<ts>-playground/` on exit.
- Only impasse `empty` blocks the loop when `wait_on_empty` is true; all other wakes run asynchronously while the world continues.
- `embody` always drains the world's stdout to work on the newest state, carrying skipped states' events forward and recording `skipped` in `runs/trace.jsonl`.

The trust boundary is OS isolation around `mind`: run the mind where it can read `home/` (`EMBODY_LIVE`) but only write `try/`. Candidates' `embody.*` and `world.*` events are dropped, candidates modifying `view/graph` or `view/ledger` are refused, and any command listed in `limits.json` `"protected"` cannot be changed or retired by the mind.

---

## `limits.json`

Unknown keys are refused at startup.

```json
{
  "per_step": 8,
  "per_day": 40,
  "free": ["a=look"],
  "stall": 3,
  "surprise": 10,
  "mind_per_day": 20,
  "mind_timeout": "20m",
  "gate_timeout": "30m",
  "retries": 1,
  "wait_on_empty": true,
  "warm_mind": false,
  "wake_every": "5m",
  "wake_daily": "18:00",
  "try_skip": ["worktrees"],
  "hold_margin": 0.1,
  "rearm_after": "30s",
  "strikes": 5,
  "mind_signal": 10,
  "dt": 0.002,
  "require_bets": false,
  "bet_policy": "enforce"
}
```

- `bet_policy` is `enforce` (default) or `observe-only`. Under `observe-only` bets are still made, settled and scored (`embody.scored`, and `embody.surprised` with `"shadow": true`), but their outcomes never reach the choice, the menu or the mind: every proposal is trusted at `1`, so wants alone rank them; no reflex is withdrawn or rearmed for lost bets; no surprise raises the signal to the mind or wakes it; and a resident decider is not told how bets settled. Failures, guards, fallbacks for failed reflexes, and the action limits work as under `enforce`. `embody run agent/ --bet-policy=observe-only|enforce` overrides it for one run.
- `require_bets: true` trusts proposals without an expectation or an open named attempt on this subject at `0.15` and wakes the mind if a non-fallback reflex acts `stall` times in a row without a bet.
- `per_day` is computed from counted `embody.sent` events over the last 24 hours (survives restarts). Refused acts record `embody.limited`.
- `wake_every` accepts an integer step count or duration (`"5m"`). A silent warm mind hears the clock once per quiet spell.
- `try_skip` names subdirectories inside `home/` omitted when syncing `try/`.

---

## Multi-subject worlds (`worlds/subjects`)

When an `at` forecast comes due on another subject, the loop indexes it by subject until that subject returns. `forecast_wait` defaults to 10,000 additional states. A return on the last allowed state counts. Expired forecasts become `void`. Set `forecast_wait` to 0 for indefinite waiting.

A state carrying `"subject": "<id>"` tracks expectations and control per subject; timed expectations (`# within: 3m`) expire even if that subject is never heard from again.

`worlds/subjects` polls views listed in `subjects.json` (each returning `[{"subject", "state", "ctx"}]`), emits one state per subject on change or after `retry` seconds, runs `{"run": "<command>", ...}` actions against the body, runs periodic `sensors`, and emits `{"tick": true}` while idle:

```json
{"domains": [{"name": "desk", "sense": "sense.tickets"}], "sensors": [{"run": "poll.inbox", "every": "15s"}], "poll": 5, "tick": 60, "retry": 300}
```

Set `wait_on_empty: false` so one unknown subject never stalls the rest.

---

## Recorded events and views

- **In `home/events.jsonl`:** `embody.initialised`, `embody.woke`, `embody.alert`, `embody.installed`, `embody.refused`, `embody.surprised`, `embody.withdrawn`, `embody.rearmed`, `embody.requalified`, `embody.held`, `embody.unsure`, `embody.experiment` (completed or interrupted window), `embody.scored` (cumulative `kept`, `missed`, `unbet`, `wanted`, `chosen`, `void`, optional `surprise` and `runs`, and new `attempts` since the last checkpoint), `embody.sent` (non-resident acts and daily-counted resident acts), `embody.limited`, `embody.failed`, `embody.reverted`, `embody.slept`, `embody.ended`.
- **In `runs/trace.jsonl`:** per-tick `{step, reflex, proposed, unsure, acts, skipped, reflex_us, step_us}`.
- **`self view graph`:** every sense and reflex with its headers.
- **`self view ledger`:** `name  kept  missed  unbet  precision  rev  wanted  chosen  void`, from this body's own `embody.scored` events: scores another body gave and `self learn` deposited (`via` `learn:*`) are not read. `self view ledger runs` adds `surprise` and `runs`.
