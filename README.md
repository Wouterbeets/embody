# embody

A bet is a small claim about the world: **here, do this, and expect that.**

`self` remembers how to propose bets and what happened. `embody.py` gives it
one turn per observation. The world supplies the observation and decides how
(or whether) to carry out the chosen action. Only a later observation counts
as evidence. An action is not a receipt.

## Try it

With Python 3, [self](https://github.com/wouterbeets/self) and jq on PATH:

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

# The world: observe a real file and allow only two operations.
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

The link fails. On the next observation `link` scores ⅓ and `write` scores
0.8 × ½, so the loop chooses `write`. The last observation confirms the file
exists. Output: `"link"`, `"write"`, `null`. Each turn started a new process;
the only memory was the log.

## Contract

- One loop per dedicated `SELF_HOME`. Pipe JSON objects in, one per line.
  Read one JSON action or `null` back per line. Keep the process open to avoid
  replaying the log on every turn. Use small, non-sensitive observations:
  each goes into the log and the proposal view's first argument.
- `self view propose '<state>'` returns an object keyed by stable bet ID.
  Each proposal needs a non-null `act` and a nonempty `expect` object. Its
  top-level fields must match the observation exactly. Already true? No bet.
  Return `null` for deliberate rest, `{}` for an impasse.
- `want` is worth (0–1, default 1). Choose the highest positive
  `want × (kept + 1) / (kept + missed + 2)`, first on ties. Only the chosen
  bet learns. Evidence follows the ID across subjects and restarts; give a
  changed strategy a fresh ID.
- `within` is a positive integer number of subsequent observations (default 1).
  Settle on the first match or miss on the last chance. Until then, wait.
  An optional `subject` string separates independent streams of observations.
- `self hear` records the observation, outcome and new bet **before** output.
  A crash can lose an action; restart never resends it. A miss or impasse
  emits `embody.wake` instead of `embody.step`. Listen with
  `self watch --follow embody.wake` and replace the view with `self make`.
  No model, supervisor, sandbox or actuator lives in the loop. The operator
  must validate actions and enforce limits outside it.

Run `python3 -B -m unittest` to exercise the loop and a disposable real `self`.
