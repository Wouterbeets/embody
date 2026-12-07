# desk

A person's desk as the world, and the person's reaction as the only teacher.

```sh
examples/desk/run    # offline: no model, no network, about ten seconds
```

Each thing that lands on the desk is one state. The next state is what the
person made of the body's work on it: they `kept` it, they had it `redone`, or
nobody had touched it and they did it `alone`. Nothing else tells the body how
it is doing.

| | |
|---|---|
| `world` | The person: eight kinds of thing, and what they do with each. |
| `mind` | No model. Woken, it reads what the person did when they had to step in, and writes that down as a reflex that bets `reaction=kept`. |
| `gate/hands` | The person's line: the body never signs anything. |
| `limits.json` | `stall: 1`, so one thing nobody wants is enough to wake the mind. |

## What a run shows

`self view load` is a view the mind makes on its first wake. Per fifty
requests: how many the body did and the person kept, how many were left to the
person, how many the person redid, and how often the mind was woken.

```
requests    body        person      redone      mind
1-50        39          11          0           11
51-100      43          4           3           2
101-150     49          0           1           0
151-200     42          4           4           0
201-250     39          4           7           2
251-300     43          6           1           0
301-350     47          3           0           2
351-400     44          3           3           0
```

The row at 201 moves by a request or so between runs: after a surprise the
world does not wait for the mind. Every other row is the same each time.

- **1 to 100.** The mind is woken twice for each kind of thing: once to find
  it has nothing to go on, once more to write down what the person did. After
  that the desk runs without it.
- **201.** The person changes their mind about invoices and expenses. Nobody
  tells the body. Two redone in a row take each reflex off the menu, `leave`
  stands in, the mind is woken once for each and rewrites it.
- **301.** Surveys start to arrive, which nobody has seen before. Two wakes.
- **The `person` column never reaches zero.** Those are contracts. The mind
  watched the person sign, wrote a reflex that signs, and the gate refused it.
  It then wrote one that leaves contracts alone, and says why in its script.
- **The stray `redone`.** Three times in a hundred the person redoes work that
  was right. One miss from a reflex with a good record is not enough to take
  it off the menu, so the mind is not woken for a mood.

The mind in this folder is ninety lines with no model in them, and the curve
still falls: the learning is in the loop. What a model adds is everything this
mind cannot do. It can guess from the request the first time, where this one
waits to be shown. It can learn that invoices over some amount go elsewhere,
where this one knows only kinds. Any executable that reads the prompt on stdin
and changes `SELF_HOME` with `self make` can stand in its place, and nothing
else in the folder changes.

## Knobs

`DESK_N` (requests, 400), `DESK_SEED` (1), `DESK_FICKLE` (how often the person
redoes right work, 0.03), `DESK_PACE` (seconds between requests, 0.01).
