# embody

A bet is a small claim about the world: **here, do this, and expect that.**

`embody.py` (95 lines, pure Python) + [`self.py`](https://github.com/Wouterbeets/self) (98 lines) = **193 lines total**.

`self` remembers how to propose bets and what happened. `embody.py` gives it
one turn per observation. The world supplies the observation and decides how
(or whether) to carry out the chosen action. Only a later observation counts
as evidence — an action is not a receipt.

## Contract

- One observation JSON object in per line, one JSON action or `null` out.
- `self view propose '<state>'` returns `{id: {act, expect, want?, within?}}`
  (`null` to rest, `{}` for an impasse).
- Each proposal needs a non-null `act` and a nonempty `expect` dict whose
  top-level fields must match the observation exactly. Already true? No bet.
- Scoring: `want × (kept + 1) / (kept + missed + 2)` (`want` in `0..1`, default `1`;
  first wins on ties). Only the chosen bet learns.
- `within` is a positive integer number of subsequent observations (default `1`).
  Settle on the first match or miss on the last chance.
- Optional `until` and `void` dicts match the observation like `expect`. When
  `until` holds, this observation is the last chance. When `void` holds, the bet
  is dropped unscored and a new one may be chosen.
- An optional `subject` string separates independent observation streams.
- `self hear` writes the observation, outcome, and new bet **before** stdout.
  The `self` log is the only checkpoint — restart never resends an action.
- A miss or impasse emits `embody.wake` instead of `embody.step`.
  No model, supervisor, sandbox, or actuator lives in the loop.

## Try it (30 seconds)

With Python 3, [`self`](https://github.com/Wouterbeets/self), and `jq` on `PATH`:

```sh
export SELF_HOME=$(mktemp -d)
self make view propose 'Make the marker appear' <<'SH'
#!/bin/sh
jq -n --argjson state "$1" '
  if $state.exists then null else {
    link:  {act:"link",  expect:{exists:true}},
    write: {act:"write", expect:{exists:true}, want:0.8}
  } end'
SH

dir=$(mktemp -d)
for turn in 1 2 3; do
  if test -f "$dir/marker"; then exists=true; else exists=false; fi
  action=$(printf '{"exists":%s}\n' "$exists" | ./embody.py)
  echo "$action"
  case "$action" in
    '"link"')  ln "$dir/missing" "$dir/marker" || : ;;
    '"write"') touch "$dir/marker" ;;
  esac
done
self view log
```

`link` fails and drops to ⅓; `write` scores 0.8 × ½ and wins. Output: `"link"`,
`"write"`, `null`. Each turn starts a fresh process — the only memory is the log.

## Small worlds & tests

```sh
python3 -B -m bench handoff    # two scripted visitors, one cold restart
python3 -B -m bench            # all six worlds, including two reversal policies
python3 -B -m unittest test_embody test_bench -v
```

See [bench/README.md](bench/README.md) for world descriptions, timing notes, and
the optional Unix socket visitor.

## Research papers

**[The Intelligence We Rent and the Competence We Own](research/competence.md)**
asks what still works when the model leaves. Six studies examine disconnected
routing, robot control, peer learning, runtime changes, transfer to new tasks
and the cost of retaining event history. [Reproduce the analysis](research/evidence.py).

[When should an agent stop trusting a successful action?](paper.md) examines
how delayed feedback, past successes and inherited code affect recovery after
conditions change. Includes a paired routing study and reproducible calculations.

## One body, many minds

**[Four generations, three kitchens and a running track](https://github.com/Wouterbeets/embody/tree/science/bench/kitchen42)**
follows one simulated Unitree G1 from motors off on the floor to all eight
kitchen tasks, a second kitchen, and a 10 m sprint. Three models took turns
writing its programs. Every life that solved all eight tasks ran on this
95-line `embody.py`, unchanged.
[Watch Kitchen 2](https://github.com/Wouterbeets/embody/blob/science/bench/kitchen42/kitchen2.mp4).

## Previous work & research (`science` branch)

The full Go runtime, `PROTOCOL.md`, `BENCHMARKS.md`, RoboCasa/MuJoCo/Zomboid
worlds, and JEPA/LeJEPA/Gap-Tissue/Spectral-Spinal lessons and demos are
preserved intact on the [`science` branch](https://github.com/Wouterbeets/embody/tree/science)
(local branch `science`, commit `e64e62c`).

Key research branches:
- `embody/primitives` (`5877bb2`) — primitive substrate & clean learner ablations
- `embody/inheritance-lab` — Second Light inheritance & predictor experiments
- `embody/living-page` — living-page v2 telemetry, canary A/B, and Proof-of-Lift
- `embody/directional-bets` — waking-Opus pilot & JEPA Scientist results
- `lab/hand-receipt` — SonicG1 grip origin receipts
